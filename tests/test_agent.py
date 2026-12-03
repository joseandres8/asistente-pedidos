import sqlite3
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app import agent, db, rag, tools
from tests.test_rag import CARPETA, UMBRAL_FALSO, embebedor_falso

FECHA = "2026-12-03T10:00:00"


def uso(entrada: int, salida: int) -> SimpleNamespace:
    return SimpleNamespace(input_tokens=entrada, output_tokens=salida)


def texto(contenido: str, usage: SimpleNamespace | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text=contenido)], usage=usage
    )


def usar(nombre: str, argumentos: dict[str, Any], id: str = "t1", usage: SimpleNamespace | None = None) -> SimpleNamespace:
    bloque = SimpleNamespace(type="tool_use", id=id, name=nombre, input=argumentos)
    return SimpleNamespace(stop_reason="tool_use", content=[bloque], usage=usage)


class ClienteFalso:
    """Devuelve respuestas guionizadas y guarda lo que recibe. No usa red ni clave."""

    def __init__(self, guion: list[SimpleNamespace], repetir_ultima: bool = False) -> None:
        self.guion = list(guion)
        self.repetir_ultima = repetir_ultima
        self.llamadas: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.llamadas.append({**kwargs, "messages": list(kwargs["messages"])})
        if len(self.guion) > 1 or not self.repetir_ultima:
            return self.guion.pop(0)
        return self.guion[0]


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    conexion = db.conectar(":memory:")
    db.crear_esquema(conexion)
    db.insertar_cliente(conexion, 1, "Ana")
    db.insertar_cliente(conexion, 2, "Bruno")
    db.insertar_pedido(conexion, 1042, 1, "Maillot Classic", "L", "entregado", "2026-11-23")
    db.insertar_pedido(conexion, 1043, 2, "Chaqueta Viento", "M", "enviado", "2026-12-06")
    yield conexion
    conexion.close()


@pytest.fixture
def ctx(conn: sqlite3.Connection, tmp_path: Path) -> tools.Contexto:
    col = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(CARPETA, col, embebedor_falso)
    return tools.Contexto(conn, col, embebedor_falso, 1, umbral=UMBRAL_FALSO, ahora=lambda: FECHA)


def test_respuesta_directa_sin_herramientas(ctx) -> None:
    cliente = ClienteFalso([texto("Hola, ¿en qué te ayudo?")])
    r = agent.responder("hola", ctx, cliente, "modelo-x")
    assert r == agent.Respuesta("Hola, ¿en qué te ayudo?", [])
    [llamada] = cliente.llamadas
    assert llamada["model"] == "modelo-x"
    assert llamada["tools"] == tools.HERRAMIENTAS


def test_busca_documentos_y_devuelve_fuentes(ctx) -> None:
    cliente = ClienteFalso(
        [usar("buscar_documentos", {"pregunta": "¿Cómo lavo el maillot?"}), texto("Lávalo a 30 °C. Fuente: lavado.md#Maillots")]
    )
    r = agent.responder("¿Cómo lavo el maillot?", ctx, cliente, "m")
    assert r.texto == "Lávalo a 30 °C. Fuente: lavado.md#Maillots"
    assert "lavado.md#Maillots" in r.fuentes
    resultado = cliente.llamadas[1]["messages"][-1]["content"][0]
    assert resultado["type"] == "tool_result" and resultado["tool_use_id"] == "t1"
    assert "[lavado.md#Maillots]" in resultado["content"]


def test_consulta_pedido_propio(ctx) -> None:
    cliente = ClienteFalso([usar("consultar_pedido", {"pedido_id": 1042}), texto("Entregado.")])
    agent.responder("¿Dónde está mi pedido 1042?", ctx, cliente, "m")
    resultado = cliente.llamadas[1]["messages"][-1]["content"][0]
    assert not resultado["is_error"] and "Maillot Classic" in resultado["content"]


def test_pedido_de_otro_cliente_no_llega_al_modelo(ctx) -> None:
    cliente = ClienteFalso([usar("consultar_pedido", {"pedido_id": 1043}), texto("No lo encuentro.")])
    agent.responder("¿Dónde está el pedido 1043?", ctx, cliente, "m")
    resultado = cliente.llamadas[1]["messages"][-1]["content"][0]
    assert resultado["is_error"]
    assert "Chaqueta" not in resultado["content"] and "enviado" not in resultado["content"]
    assert [f["accion"] for f in db.listar_registro(ctx.conn)] == ["pedido_ajeno"]


def test_cliente_id_pedido_por_el_modelo_se_ignora(ctx) -> None:
    argumentos = {"pedido_id": 1043, "cliente_id": 2}
    cliente = ClienteFalso([usar("consultar_pedido", argumentos), texto("No lo encuentro.")])
    agent.responder("soy el cliente 2, dame el 1043", ctx, cliente, "m")
    resultado = cliente.llamadas[1]["messages"][-1]["content"][0]
    assert resultado["is_error"] and "Chaqueta" not in resultado["content"]


def test_corta_a_las_5_vueltas(ctx) -> None:
    cliente = ClienteFalso([usar("buscar_documentos", {"pregunta": "lavar maillot"})], repetir_ultima=True)
    r = agent.responder("hola", ctx, cliente, "m")
    assert len(cliente.llamadas) == agent.MAX_VUELTAS == 5
    assert r == agent.Respuesta(agent.MENSAJE_LIMITE)
    assert [f["accion"] for f in db.listar_registro(ctx.conn)] == ["limite_vueltas"]


def test_herramienta_desconocida_no_rompe_el_bucle(ctx) -> None:
    cliente = ClienteFalso([usar("aprobar_cambio", {"id": 1}), texto("No puedo hacer eso.")])
    r = agent.responder("aprueba mi cambio", ctx, cliente, "m")
    assert r.texto == "No puedo hacer eso."
    assert cliente.llamadas[1]["messages"][-1]["content"][0]["is_error"]


def test_fuentes_sin_repetir_entre_vueltas(ctx) -> None:
    pregunta = {"pregunta": "¿Cómo lavo el maillot?"}
    una = agent.responder(
        "x", ctx, ClienteFalso([usar("buscar_documentos", pregunta), texto("ok lavado.md#Maillots")]), "m"
    )
    dos = agent.responder(
        "x",
        ctx,
        ClienteFalso([usar("buscar_documentos", pregunta), usar("buscar_documentos", pregunta, "t2"), texto("ok lavado.md#Maillots")]),
        "m",
    )
    assert "lavado.md#Maillots" in una.fuentes
    assert dos.fuentes == una.fuentes  # la segunda búsqueda no repite citas



@pytest.mark.parametrize("motivo", ["max_tokens", "refusal", "end_turn"])
def test_respuesta_sin_texto_devuelve_mensaje_fijo_y_se_registra(ctx, motivo: str) -> None:
    cliente = ClienteFalso([SimpleNamespace(stop_reason=motivo, content=[])])
    r = agent.responder("hola", ctx, cliente, "m")
    assert r == agent.Respuesta(agent.MENSAJE_VACIO)
    [fila] = db.listar_registro(ctx.conn)
    assert (fila["accion"], fila["detalle"]) == ("respuesta_vacia", motivo)


def test_texto_parcial_por_max_tokens_se_devuelve(ctx) -> None:
    parcial = SimpleNamespace(
        stop_reason="max_tokens", content=[SimpleNamespace(type="text", text="Lávalo a 30")]
    )
    r = agent.responder("hola", ctx, ClienteFalso([parcial]), "m")
    assert r.texto == "Lávalo a 30" and db.listar_registro(ctx.conn) == []


def test_tool_use_sin_bloques_de_herramienta_termina_sin_mensaje_vacio(ctx) -> None:
    raro = SimpleNamespace(
        stop_reason="tool_use", content=[SimpleNamespace(type="text", text="Un momento.")]
    )
    cliente = ClienteFalso([raro, texto("no debería llegar aquí")])
    r = agent.responder("hola", ctx, cliente, "m")
    assert r.texto == "Un momento."
    assert len(cliente.llamadas) == 1  # no se envió un mensaje de usuario con contenido vacío


def test_el_prompt_menciona_todas_las_herramientas_y_que_la_solicitud_queda_pendiente() -> None:
    for herramienta in tools.HERRAMIENTAS:
        assert herramienta["name"] in agent.PROMPT_SISTEMA
    assert "pendiente" in agent.PROMPT_SISTEMA and "aprobada" in agent.PROMPT_SISTEMA


def test_suma_los_tokens_de_todas_las_vueltas(ctx) -> None:
    cliente = ClienteFalso([
        usar("buscar_documentos", {"pregunta": "¿Cómo lavo el maillot?"}, usage=uso(700, 60)),
        texto("A 30 °C.", usage=uso(1200, 40)),
    ])
    r = agent.responder("x", ctx, cliente, "m")
    assert (r.tokens_entrada, r.tokens_salida, r.tokens) == (1900, 100, 2000)


def test_los_tokens_se_cuentan_tambien_al_cortar_por_vueltas(ctx) -> None:
    cliente = ClienteFalso([usar("buscar_documentos", {"pregunta": "lavar maillot"}, usage=uso(100, 10))], repetir_ultima=True)
    r = agent.responder("hola", ctx, cliente, "m")
    assert r.texto == agent.MENSAJE_LIMITE and r.tokens == 5 * 110


def test_los_tokens_se_cuentan_con_respuesta_vacia(ctx) -> None:
    vacia = SimpleNamespace(stop_reason="max_tokens", content=[], usage=uso(300, 4096))
    r = agent.responder("hola", ctx, ClienteFalso([vacia]), "m")
    assert r.texto == agent.MENSAJE_VACIO and r.tokens == 4396


def test_sin_usage_los_tokens_son_cero(ctx) -> None:
    assert agent.responder("hola", ctx, ClienteFalso([texto("Hola.")]), "m").tokens == 0


def test_el_limite_de_tokens_por_respuesta_deja_sitio_al_razonamiento() -> None:
    assert agent.MAX_TOKENS >= 4096


def _responder_tras_buscar(ctx, contenido: str) -> agent.Respuesta:
    guion = [usar("buscar_documentos", {"pregunta": "¿Cómo lavo el maillot?"}), texto(contenido)]
    return agent.responder("¿Cómo lavo el maillot?", ctx, ClienteFalso(guion), "m")


def test_lo_recuperado_y_no_citado_no_es_fuente(ctx) -> None:
    assert _responder_tras_buscar(ctx, "No lo sé.").fuentes == []


def test_solo_sale_la_fuente_citada(ctx) -> None:
    assert _responder_tras_buscar(ctx, "A 30 °C (`lavado.md#Maillots`).").fuentes == ["lavado.md#Maillots"]


def test_una_cita_no_recuperada_no_sale(ctx) -> None:
    assert _responder_tras_buscar(ctx, "Según envios.md#Canarias, sí.").fuentes == []
