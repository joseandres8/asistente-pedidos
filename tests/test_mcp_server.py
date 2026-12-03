import asyncio
import json
from datetime import date
from pathlib import Path

import pytest
from mcp.client.client import Client
from mcp.server.mcpserver import MCPServer

from app import config, datos_demo, db, mcp_server, rag, tools
from tests.test_rag import CARPETA, UMBRAL_FALSO, embebedor_falso


@pytest.fixture
def entorno_mcp(tmp_path: Path):
    ruta_db = tmp_path / "rampa.db"
    datos_demo.crear_base_demo(ruta_db, date.today())
    coleccion = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(CARPETA, coleccion, embebedor_falso)
    return ruta_db, coleccion


def _servidor(entorno_mcp, cliente_id: int = 1) -> MCPServer:
    ruta_db, coleccion = entorno_mcp
    cfg = config.ConfigMCP(cliente_id=cliente_id, ruta_db=ruta_db)
    return mcp_server.crear_servidor(cfg, coleccion, embebedor_falso, umbral=UMBRAL_FALSO)


def _llamar(servidor: MCPServer, nombre: str, argumentos: dict):
    async def ir():
        async with Client(servidor) as cliente:
            return await cliente.call_tool(nombre, argumentos)

    return asyncio.run(ir())


def _texto(resultado) -> str:
    return "".join(c.text for c in resultado.content)


def _acciones(entorno_mcp) -> list[str]:
    conn = db.conectar(entorno_mcp[0])
    try:
        return [f["accion"] for f in db.listar_registro(conn)]
    finally:
        conn.close()


# --- qué se expone ---


def test_expone_solo_las_dos_herramientas_de_lectura(entorno_mcp) -> None:
    async def listar():
        async with Client(_servidor(entorno_mcp)) as cliente:
            return (await cliente.list_tools()).tools

    herramientas = asyncio.run(listar())
    assert {h.name for h in herramientas} == {"buscar_documentos", "consultar_pedido"} == set(mcp_server.HERRAMIENTAS_EXPUESTAS)
    assert not any(p in h.name for h in herramientas for p in ("solicitar", "aprob", "decid"))


def test_ningun_esquema_ofrece_cliente_id_y_las_descripciones_son_las_de_tools(entorno_mcp) -> None:
    async def listar():
        async with Client(_servidor(entorno_mcp)) as cliente:
            return (await cliente.list_tools()).tools

    for h in asyncio.run(listar()):
        assert "cliente_id" not in h.input_schema["properties"]
        assert h.description == next(x["description"] for x in tools.HERRAMIENTAS if x["name"] == h.name)


# --- comportamiento ---


def test_consulta_un_pedido_propio(entorno_mcp) -> None:
    r = _llamar(_servidor(entorno_mcp), "consultar_pedido", {"pedido_id": 1042})
    assert not r.is_error
    assert json.loads(_texto(r))["producto"] == "Maillot Classic"


def test_pedido_ajeno_no_filtra_datos_y_queda_registrado(entorno_mcp) -> None:
    r = _llamar(_servidor(entorno_mcp), "consultar_pedido", {"pedido_id": 1043})  # es del cliente 2
    assert r.is_error and tools.NO_ENCONTRADO.format(1043) in _texto(r)
    assert "Chaqueta" not in _texto(r) and "enviado" not in _texto(r)
    assert _acciones(entorno_mcp) == ["pedido_ajeno"]


def test_el_cliente_lo_fija_la_configuracion(entorno_mcp) -> None:
    # Con el cliente 2 en la configuración, el 1043 es suyo y el 1042 es ajeno.
    servidor = _servidor(entorno_mcp, cliente_id=2)
    assert not _llamar(servidor, "consultar_pedido", {"pedido_id": 1043}).is_error
    assert _llamar(servidor, "consultar_pedido", {"pedido_id": 1042}).is_error


def test_un_cliente_id_en_los_argumentos_no_cambia_quien_es(entorno_mcp) -> None:
    r = _llamar(_servidor(entorno_mcp), "consultar_pedido", {"pedido_id": 1043, "cliente_id": 2})
    assert "Chaqueta" not in _texto(r)


@pytest.mark.parametrize("pedido_id", [0, -1, 10**30])
def test_pedido_id_fuera_de_rango_es_un_error_controlado(entorno_mcp, pedido_id: int) -> None:
    assert _llamar(_servidor(entorno_mcp), "consultar_pedido", {"pedido_id": pedido_id}).is_error


def test_busca_documentos_con_su_fuente(entorno_mcp) -> None:
    r = _llamar(_servidor(entorno_mcp), "buscar_documentos", {"pregunta": "¿Cómo lavo el maillot?"})
    assert not r.is_error and "[lavado.md#Maillots]" in _texto(r)


def test_una_excepcion_inesperada_no_filtra_detalles(entorno_mcp, monkeypatch: pytest.MonkeyPatch) -> None:
    def revienta(*args, **kwargs):
        raise RuntimeError("secreto-interno /ruta/privada")

    monkeypatch.setattr(tools, "ejecutar_herramienta", revienta)
    r = _llamar(_servidor(entorno_mcp), "consultar_pedido", {"pedido_id": 1042})
    assert r.is_error and "secreto-interno" not in _texto(r) and "/ruta/privada" not in _texto(r)


def test_llamadas_simultaneas_no_chocan_con_sqlite(entorno_mcp) -> None:
    async def varias():
        async with Client(_servidor(entorno_mcp)) as cliente:
            return await asyncio.gather(*[
                cliente.call_tool("consultar_pedido", {"pedido_id": 1042 if i % 2 else 1043}) for i in range(30)
            ])

    resultados = asyncio.run(varias())
    assert [r.is_error for r in resultados] == [bool(i % 2 == 0) for i in range(30)]


# --- configuración y arranque ---


def _entorno(entorno_mcp, tmp_path: Path, **extra: str) -> dict[str, str]:
    return {"MCP_CLIENTE_ID": "1", "RAMPA_DB": str(entorno_mcp[0]), "RAMPA_CHROMA": str(tmp_path / "chroma-arranque"), **extra}


def test_config_mcp_no_exige_la_clave_ni_el_token() -> None:
    cfg = config.cargar_config_mcp({"MCP_CLIENTE_ID": "3"})
    assert cfg.cliente_id == 3
    assert not hasattr(cfg, "api_key") and not hasattr(cfg, "admin_token")


@pytest.mark.parametrize("valor", [None, "", "abc", "0", "-1", "1.5", str(2**31)])
def test_config_mcp_rechaza_un_cliente_invalido(valor) -> None:
    entorno = {} if valor is None else {"MCP_CLIENTE_ID": valor}
    with pytest.raises(config.ErrorConfig, match="MCP_CLIENTE_ID"):
        config.cargar_config_mcp(entorno)


def test_las_rutas_de_datos_se_pueden_cambiar_por_entorno() -> None:
    cfg = config.cargar_config_mcp({"MCP_CLIENTE_ID": "1", "RAMPA_DB": "/datos/r.db", "RAMPA_CHROMA": "/datos/c"})
    assert (cfg.ruta_db, cfg.ruta_chroma) == (Path("/datos/r.db"), Path("/datos/c"))
    api = config.cargar_config({"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": "x" * 32, "RAMPA_DB": "/datos/r.db"})
    assert api.ruta_db == Path("/datos/r.db") and api.ruta_chroma == config.RUTA_CHROMA_DEFECTO


def test_comprobar_funciona_y_no_escribe_en_stdout(entorno_mcp, tmp_path: Path, capsys) -> None:
    assert mcp_server.main(["--comprobar"], _entorno(entorno_mcp, tmp_path), embebedor_falso) == 0
    salida = capsys.readouterr()
    assert salida.out == "" and "12 fragmentos" in salida.err  # stdout queda libre para el protocolo


def test_arrancar_sirve_por_stdio(entorno_mcp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    transportes: list[str] = []
    monkeypatch.setattr(MCPServer, "run", lambda self, transport="stdio", **kw: transportes.append(transport))
    assert mcp_server.main([], _entorno(entorno_mcp, tmp_path), embebedor_falso) == 0
    assert transportes == ["stdio"]


def test_cliente_inexistente_impide_arrancar(entorno_mcp, tmp_path: Path, capsys) -> None:
    assert mcp_server.main(["--comprobar"], _entorno(entorno_mcp, tmp_path, MCP_CLIENTE_ID="99"), embebedor_falso) == 2
    assert "no existe" in capsys.readouterr().err


def test_sin_base_de_datos_dice_como_crearla(tmp_path: Path, capsys) -> None:
    entorno = {"MCP_CLIENTE_ID": "1", "RAMPA_DB": str(tmp_path / "no-existe.db")}
    assert mcp_server.main(["--comprobar"], entorno, embebedor_falso) == 2
    assert "datos_demo" in capsys.readouterr().err


def test_sin_cliente_configurado_impide_arrancar(capsys) -> None:
    assert mcp_server.main(["--comprobar"], {}, embebedor_falso) == 2
    assert "MCP_CLIENTE_ID" in capsys.readouterr().err
