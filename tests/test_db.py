import sqlite3
from collections.abc import Iterator

import pytest

from app import db


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    conexion = db.conectar(":memory:")
    db.crear_esquema(conexion)
    yield conexion
    conexion.close()


def test_crea_las_cuatro_tablas(conn: sqlite3.Connection) -> None:
    assert db.listar_tablas(conn) == ["clientes", "pedidos", "registro", "solicitudes"]


def test_crear_esquema_dos_veces_no_falla(conn: sqlite3.Connection) -> None:
    db.crear_esquema(conn)
    assert len(db.listar_tablas(conn)) == 4


def test_inserta_y_lista_pedido(conn: sqlite3.Connection) -> None:
    db.insertar_cliente(conn, 1, "Ana")
    db.insertar_pedido(conn, 7, 1, "Maillot", "M", "entregado", "2026-01-10")

    [pedido] = db.listar_pedidos(conn)
    assert dict(pedido) == {
        "id": 7,
        "cliente_id": 1,
        "producto": "Maillot",
        "talla": "M",
        "estado": "entregado",
        "fecha_entrega": "2026-01-10",
    }


def test_rechaza_estado_invalido(conn: sqlite3.Connection) -> None:
    db.insertar_cliente(conn, 1, "Ana")
    with pytest.raises(sqlite3.IntegrityError):
        db.insertar_pedido(conn, 7, 1, "Maillot", "M", "perdido", None)


def test_rechaza_pedido_de_cliente_inexistente(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db.insertar_pedido(conn, 7, 99, "Maillot", "M", "entregado", None)


def test_un_fallo_no_deja_datos_a_medias(conn: sqlite3.Connection) -> None:
    db.insertar_cliente(conn, 1, "Ana")
    with pytest.raises(sqlite3.IntegrityError):
        db.insertar_pedido(conn, 7, 1, "Maillot", "M", "perdido", None)
    assert db.listar_pedidos(conn) == []


def _con_dos_clientes(conn: sqlite3.Connection) -> None:
    db.insertar_cliente(conn, 1, "Ana")
    db.insertar_cliente(conn, 2, "Bruno")
    db.insertar_pedido(conn, 7, 1, "Maillot", "M", "entregado", "2026-01-10")


def test_obtener_pedido_propio(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    pedido = db.obtener_pedido(conn, 7, 1)
    assert pedido is not None and pedido["producto"] == "Maillot"


def test_obtener_pedido_ajeno_es_none(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    assert db.obtener_pedido(conn, 7, 2) is None


def test_obtener_pedido_inexistente_es_none(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    assert db.obtener_pedido(conn, 999, 1) is None


def test_existe_cliente(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    assert db.existe_cliente(conn, 1) is True
    assert db.existe_cliente(conn, 99) is False


def test_registro_admite_cliente_inexistente(conn: sqlite3.Connection) -> None:
    db.insertar_registro(conn, "2026-12-03T10:00:00", 99, "pedido_ajeno", "pedido 7")
    [fila] = db.listar_registro(conn)
    assert (fila["cliente_id"], fila["accion"], fila["detalle"]) == (99, "pedido_ajeno", "pedido 7")
