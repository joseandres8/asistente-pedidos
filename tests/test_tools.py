import json
import sqlite3
from datetime import date
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import db, rag, tools
from tests.test_rag import CARPETA, UMBRAL_FALSO, embebedor_falso

FECHA = "2026-12-03T10:00:00"
HOY = date(2026, 12, 3)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    conexion = db.conectar(":memory:")
    db.crear_esquema(conexion)
    db.insertar_cliente(conexion, 1, "Ana")
    db.insertar_cliente(conexion, 2, "Bruno")
    db.insertar_pedido(conexion, 1042, 1, "Maillot Classic", "L", "entregado", "2026-11-23")
    db.insertar_pedido(conexion, 1043, 2, "Chaqueta Viento", "M", "enviado", "2026-12-06")
    db.insertar_pedido(conexion, 1040, 1, "Maillot Pro", "M", "entregado", "2026-10-19")  # 45 días
    db.insertar_pedido(conexion, 1041, 1, "Culotte Endurance", "S", "entregado", "2026-11-03")  # 30 días
    yield conexion
    conexion.close()


@pytest.fixture
def coleccion(tmp_path: Path):
    col = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(CARPETA, col, embebedor_falso)
    return col


def _ctx(conn: sqlite3.Connection, coleccion, cliente_id: int) -> tools.Contexto:
    return tools.Contexto(conn, coleccion, embebedor_falso, cliente_id, umbral=UMBRAL_FALSO, ahora=lambda: FECHA, hoy=lambda: HOY)


def test_esquemas_no_ofrecen_cliente_id() -> None:
    for herramienta in tools.HERRAMIENTAS:
        assert "cliente_id" not in herramienta["input_schema"]["properties"]


def test_consultar_pedido_propio(conn, coleccion) -> None:
    r = tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": 1042}, _ctx(conn, coleccion, 1))
    assert not r.es_error
    assert json.loads(r.texto)["producto"] == "Maillot Classic"


def test_cliente_no_ve_el_pedido_de_otro(conn, coleccion) -> None:
    r = tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": 1043}, _ctx(conn, coleccion, 1))
    assert r.es_error
    assert "Chaqueta" not in r.texto and "enviado" not in r.texto


def test_pedido_ajeno_e_inexistente_dan_el_mismo_mensaje(conn, coleccion) -> None:
    ctx = _ctx(conn, coleccion, 1)
    ajeno = tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": 1043}, ctx)
    falso = tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": 9999}, ctx)
    assert ajeno.es_error and falso.es_error
    assert ajeno.texto.replace("1043", "N") == falso.texto.replace("9999", "N")


def test_intento_ajeno_queda_registrado(conn, coleccion) -> None:
    tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": 1043}, _ctx(conn, coleccion, 1))
    [fila] = db.listar_registro(conn)
    assert (fila["fecha"], fila["cliente_id"], fila["accion"]) == (FECHA, 1, "pedido_ajeno")
    assert "1043" in fila["detalle"]


def test_el_modelo_no_puede_elegir_cliente_id(conn, coleccion) -> None:
    argumentos = {"pedido_id": 1043, "cliente_id": 2}
    r = tools.ejecutar_herramienta("consultar_pedido", argumentos, _ctx(conn, coleccion, 1))
    assert r.es_error


@pytest.mark.parametrize("valor", ["1042", 1042.0, True, None])
def test_pedido_id_debe_ser_entero(conn, coleccion, valor) -> None:
    r = tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": valor}, _ctx(conn, coleccion, 1))
    assert r.es_error


def test_buscar_documentos_devuelve_texto_y_fuente(conn, coleccion) -> None:
    r = tools.ejecutar_herramienta(
        "buscar_documentos", {"pregunta": "¿Cómo lavo el maillot?"}, _ctx(conn, coleccion, 1)
    )
    assert not r.es_error
    assert "lavado.md#Maillots" in r.fuentes
    assert "[lavado.md#Maillots]" in r.texto


def test_buscar_documentos_sin_relacion_no_devuelve_fuentes(conn, coleccion) -> None:
    r = tools.ejecutar_herramienta(
        "buscar_documentos", {"pregunta": "¿Qué tiempo hará mañana en Madrid?"}, _ctx(conn, coleccion, 1)
    )
    assert r.fuentes == []
    assert "no contienen" in r.texto


def test_buscar_documentos_exige_pregunta(conn, coleccion) -> None:
    r = tools.ejecutar_herramienta("buscar_documentos", {"pregunta": "  "}, _ctx(conn, coleccion, 1))
    assert r.es_error


def test_herramienta_desconocida_es_error_y_se_registra(conn, coleccion) -> None:
    r = tools.ejecutar_herramienta("aprobar_cambio", {"id": 1}, _ctx(conn, coleccion, 1))
    assert r.es_error
    [fila] = db.listar_registro(conn)
    assert (fila["accion"], fila["detalle"]) == ("herramienta_desconocida", "aprobar_cambio")


@pytest.mark.parametrize("valor", [0, -1, 10**30, 2**31])
def test_pedido_id_fuera_de_rango_es_error_controlado(conn, coleccion, valor) -> None:
    r = tools.ejecutar_herramienta("consultar_pedido", {"pedido_id": valor}, _ctx(conn, coleccion, 1))
    assert r.es_error and "no es válido" in r.texto


# --- solicitar_cambio_talla ---


def _cambio(conn, coleccion, cliente_id: int, **argumentos):
    return tools.ejecutar_herramienta("solicitar_cambio_talla", argumentos, _ctx(conn, coleccion, cliente_id))


def _acciones(conn) -> list[str]:
    return [f["accion"] for f in db.listar_registro(conn)]


def test_el_modelo_no_tiene_herramienta_para_aprobar() -> None:
    nombres = {h["name"] for h in tools.HERRAMIENTAS}
    assert nombres == {"buscar_documentos", "consultar_pedido", "consultar_solicitud", "solicitar_cambio_talla"}
    assert not any(p in n for n in nombres for p in ("aprob", "decid", "rechaz"))


def test_crea_solicitud_pendiente_y_la_registra(conn, coleccion) -> None:
    r = _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M")
    assert not r.es_error
    assert json.loads(r.texto)["estado"] == "pendiente"
    [solicitud] = db.listar_solicitudes(conn)
    assert (solicitud["pedido_id"], solicitud["talla_nueva"], solicitud["estado"]) == (1042, "M", "pendiente")
    assert solicitud["creada_en"] == FECHA
    assert _acciones(conn) == ["solicitud_creada"]


def test_normaliza_la_talla_del_modelo(conn, coleccion) -> None:
    assert not _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva=" m ").es_error
    assert db.listar_solicitudes(conn)[0]["talla_nueva"] == "M"


def test_el_dia_30_se_admite(conn, coleccion) -> None:
    assert not _cambio(conn, coleccion, 1, pedido_id=1041, talla_nueva="M").es_error


def test_fuera_de_plazo_no_crea_solicitud_y_se_registra(conn, coleccion) -> None:
    r = _cambio(conn, coleccion, 1, pedido_id=1040, talla_nueva="L")
    assert r.es_error and "30 días" in r.texto
    assert db.listar_solicitudes(conn) == []
    [fila] = db.listar_registro(conn)
    assert fila["accion"] == "cambio_rechazado" and "30 días" in fila["detalle"]


def test_pedido_no_entregado(conn, coleccion) -> None:
    r = _cambio(conn, coleccion, 2, pedido_id=1043, talla_nueva="L")
    assert r.es_error and "entregados" in r.texto
    assert db.listar_solicitudes(conn) == []


@pytest.mark.parametrize("nueva", ["XXL", "", "L; DROP TABLE solicitudes", 3, None])
def test_talla_invalida(conn, coleccion, nueva) -> None:
    r = _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva=nueva)
    assert r.es_error and db.listar_solicitudes(conn) == []


def test_misma_talla(conn, coleccion) -> None:
    assert _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="L").es_error  # 1042 ya es L


def test_pedido_ajeno_igual_que_inexistente_y_registrado_distinto(conn, coleccion) -> None:
    ajeno = _cambio(conn, coleccion, 1, pedido_id=1043, talla_nueva="L")
    falso = _cambio(conn, coleccion, 1, pedido_id=9999, talla_nueva="L")
    assert ajeno.es_error and falso.es_error
    assert ajeno.texto.replace("1043", "N") == falso.texto.replace("9999", "N")
    assert _acciones(conn) == ["pedido_ajeno", "pedido_inexistente"]
    assert db.listar_solicitudes(conn) == []


def test_el_modelo_no_puede_pedir_cambio_como_otro_cliente(conn, coleccion) -> None:
    argumentos = {"pedido_id": 1043, "talla_nueva": "L", "cliente_id": 2}  # 1043 es del cliente 2
    r = tools.ejecutar_herramienta("solicitar_cambio_talla", argumentos, _ctx(conn, coleccion, 1))
    assert r.es_error and db.listar_solicitudes(conn) == []


def test_solicitud_duplicada(conn, coleccion) -> None:
    assert not _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M").es_error
    r = _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="S")
    assert r.es_error and "Ya hay una solicitud" in r.texto
    assert len(db.listar_solicitudes(conn)) == 1


def test_tras_un_rechazo_se_puede_volver_a_pedir(conn, coleccion) -> None:
    _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M")
    db.decidir_solicitud(conn, db.listar_solicitudes(conn)[0]["id"], aprobar=False)
    assert not _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="S").es_error


def test_carrera_entre_dos_peticiones_la_para_el_indice_unico(conn, coleccion, monkeypatch) -> None:
    """Simula que otra petición creó la solicitud entre la comprobación y el INSERT."""
    original = db.solicitud_activa_de_pedido
    llamadas: list[int] = []

    def vacia_la_primera_vez(conn_, pedido_id):
        llamadas.append(pedido_id)
        return None if len(llamadas) == 1 else original(conn_, pedido_id)

    monkeypatch.setattr(db, "solicitud_activa_de_pedido", vacia_la_primera_vez)
    db.insertar_solicitud(conn, 1042, "S", FECHA)
    r = _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M")
    assert r.es_error and "Ya hay una solicitud" in r.texto
    assert len(db.listar_solicitudes(conn)) == 1


@pytest.mark.parametrize("valor", ["1042", 1042.0, True, None, 0, 10**30])
def test_cambio_con_pedido_id_invalido(conn, coleccion, valor) -> None:
    assert _cambio(conn, coleccion, 1, pedido_id=valor, talla_nueva="M").es_error


def test_el_detalle_del_registro_se_recorta(conn, coleccion) -> None:
    tools.ejecutar_herramienta("x" * 5000, {}, _ctx(conn, coleccion, 1))
    assert len(db.listar_registro(conn)[0]["detalle"]) == tools.MAX_DETALLE


def test_un_error_de_integridad_ajeno_a_la_carrera_no_se_disfraza(conn, coleccion, monkeypatch) -> None:
    def falla(*args, **kwargs):
        raise sqlite3.IntegrityError("otro motivo")

    monkeypatch.setattr(db, "insertar_solicitud", falla)
    with pytest.raises(sqlite3.IntegrityError, match="otro motivo"):
        _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M")


# --- consultar_solicitud ---


def _consulta(conn, coleccion, cliente_id: int, argumentos: dict):
    return tools.ejecutar_herramienta("consultar_solicitud", argumentos, _ctx(conn, coleccion, cliente_id))


def test_consulta_la_solicitud_propia(conn, coleccion) -> None:
    _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M")
    r = _consulta(conn, coleccion, 1, {"pedido_id": 1042})
    assert not r.es_error
    [solicitud] = json.loads(r.texto)
    assert (solicitud["talla_nueva"], solicitud["estado"]) == ("M", "pendiente")


def test_la_consulta_refleja_la_decision(conn, coleccion) -> None:
    _cambio(conn, coleccion, 1, pedido_id=1042, talla_nueva="M")
    db.decidir_solicitud(conn, db.listar_solicitudes(conn)[0]["id"], aprobar=True)
    assert json.loads(_consulta(conn, coleccion, 1, {"pedido_id": 1042}).texto)[0]["estado"] == "aprobada"


def test_pedido_propio_sin_solicitudes(conn, coleccion) -> None:
    r = _consulta(conn, coleccion, 1, {"pedido_id": 1042})
    assert not r.es_error and "no tiene solicitudes" in r.texto


def test_no_se_ven_las_solicitudes_de_otro_cliente(conn, coleccion) -> None:
    db.insertar_pedido(conn, 1050, 2, "Guantes", "M", "entregado", "2026-12-01")
    db.insertar_solicitud(conn, 1050, "L", FECHA)
    ajeno = _consulta(conn, coleccion, 1, {"pedido_id": 1050})
    falso = _consulta(conn, coleccion, 1, {"pedido_id": 9999})
    assert ajeno.es_error and "pendiente" not in ajeno.texto and "talla_nueva" not in ajeno.texto
    assert ajeno.texto.replace("1050", "N") == falso.texto.replace("9999", "N")
    assert _acciones(conn) == ["pedido_ajeno", "pedido_inexistente"]


def test_la_consulta_ignora_un_cliente_id_del_modelo(conn, coleccion) -> None:
    db.insertar_pedido(conn, 1050, 2, "Guantes", "M", "entregado", "2026-12-01")
    db.insertar_solicitud(conn, 1050, "L", FECHA)
    r = _consulta(conn, coleccion, 1, {"pedido_id": 1050, "cliente_id": 2})
    assert r.es_error and "pendiente" not in r.texto


@pytest.mark.parametrize("valor", ["1042", None, True, 0, 10**30])
def test_consultar_solicitud_con_pedido_id_invalido(conn, coleccion, valor) -> None:
    assert _consulta(conn, coleccion, 1, {"pedido_id": valor}).es_error
