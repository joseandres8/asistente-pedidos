import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import db, rag, tools
from tests.test_rag import CARPETA, UMBRAL_FALSO, embebedor_falso

FECHA = "2026-12-03T10:00:00"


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
def coleccion(tmp_path: Path):
    col = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(CARPETA, col, embebedor_falso)
    return col


def _ctx(conn: sqlite3.Connection, coleccion, cliente_id: int) -> tools.Contexto:
    return tools.Contexto(conn, coleccion, embebedor_falso, cliente_id, umbral=UMBRAL_FALSO, ahora=lambda: FECHA)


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
    assert (fila["fecha"], fila["cliente_id"], fila["accion"]) == (FECHA, 1, "pedido_no_disponible")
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
