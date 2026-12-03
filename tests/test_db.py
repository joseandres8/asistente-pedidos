import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path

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


def test_existe_pedido(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    assert db.existe_pedido(conn, 7) is True
    assert db.existe_pedido(conn, 8) is False


def test_insertar_solicitud_nace_pendiente(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    id_ = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    solicitud = db.obtener_solicitud(conn, id_)
    assert solicitud is not None
    assert (solicitud["pedido_id"], solicitud["talla_nueva"], solicitud["estado"]) == (7, "L", "pendiente")


def test_obtener_solicitud_inexistente(conn: sqlite3.Connection) -> None:
    assert db.obtener_solicitud(conn, 99) is None


def test_solicitud_para_pedido_inexistente_falla(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        db.insertar_solicitud(conn, 999, "L", "2026-12-03T10:00:00")


def test_solicitud_activa_cuenta_pendiente_y_aprobada_no_rechazada(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    assert db.solicitud_activa_de_pedido(conn, 7) is None
    id_ = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    assert db.solicitud_activa_de_pedido(conn, 7)["id"] == id_
    db.decidir_solicitud(conn, id_, aprobar=True)
    assert db.solicitud_activa_de_pedido(conn, 7)["estado"] == "aprobada"


def test_solicitud_rechazada_permite_pedir_otra(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    id_ = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    db.decidir_solicitud(conn, id_, aprobar=False)
    assert db.solicitud_activa_de_pedido(conn, 7) is None


def test_decidir_cambia_el_estado(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    id_ = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    assert db.decidir_solicitud(conn, id_, aprobar=True) is True
    assert db.obtener_solicitud(conn, id_)["estado"] == "aprobada"


def test_no_se_puede_decidir_dos_veces(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    id_ = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    db.decidir_solicitud(conn, id_, aprobar=True)
    assert db.decidir_solicitud(conn, id_, aprobar=False) is False
    assert db.obtener_solicitud(conn, id_)["estado"] == "aprobada"


def test_decidir_solicitud_inexistente_es_false(conn: sqlite3.Connection) -> None:
    assert db.decidir_solicitud(conn, 99, aprobar=True) is False


def test_aprobar_no_cambia_la_talla_del_pedido(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    id_ = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    db.decidir_solicitud(conn, id_, aprobar=True)
    assert db.obtener_pedido(conn, 7, 1)["talla"] == "M"


def test_el_indice_unico_impide_dos_solicitudes_activas(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    with pytest.raises(sqlite3.IntegrityError):
        db.insertar_solicitud(conn, 7, "S", "2026-12-03T10:05:00")


def test_decisiones_simultaneas_solo_gana_una(tmp_path: Path) -> None:
    ruta = tmp_path / "d.db"
    principal = db.conectar(ruta)
    db.crear_esquema(principal)
    db.insertar_cliente(principal, 1, "Ana")
    db.insertar_pedido(principal, 7, 1, "Maillot", "M", "entregado", "2026-12-01")
    solicitud_id = db.insertar_solicitud(principal, 7, "L", "2026-12-03T10:00:00")
    resultados: list[bool] = []
    salida = threading.Barrier(8)

    def decidir(aprobar: bool) -> None:
        conexion = db.conectar(ruta)  # una conexión por hilo, como en la API
        salida.wait()
        resultados.append(db.decidir_solicitud(conexion, solicitud_id, aprobar))
        conexion.close()

    hilos = [threading.Thread(target=decidir, args=(i % 2 == 0,)) for i in range(8)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert sorted(resultados) == [False] * 7 + [True]
    assert db.obtener_solicitud(principal, solicitud_id)["estado"] in ("aprobada", "rechazada")
    principal.close()


def test_listar_solicitudes_de_pedido(conn: sqlite3.Connection) -> None:
    _con_dos_clientes(conn)
    assert db.listar_solicitudes_de_pedido(conn, 7) == []
    primera = db.insertar_solicitud(conn, 7, "L", "2026-12-03T10:00:00")
    db.decidir_solicitud(conn, primera, aprobar=False)
    segunda = db.insertar_solicitud(conn, 7, "S", "2026-12-03T11:00:00")
    assert [f["id"] for f in db.listar_solicitudes_de_pedido(conn, 7)] == [primera, segunda]


def test_escrituras_concurrentes_no_dan_database_is_locked(tmp_path: Path) -> None:
    """La API abre una conexión por petición y varias pueden escribir a la vez (registro, solicitudes)."""
    ruta = tmp_path / "c.db"
    principal = db.conectar(ruta)
    db.crear_esquema(principal)
    errores: list[Exception] = []
    salida = threading.Barrier(8)

    def escribir(hilo: int) -> None:
        conexion = db.conectar(ruta)
        try:
            salida.wait()
            for i in range(25):
                db.insertar_registro(conexion, "2026-12-03T10:00:00", hilo, "carga", f"{hilo}-{i}")
        except Exception as error:  # noqa: BLE001 - lo que queremos ver es cualquier fallo
            errores.append(error)
        finally:
            conexion.close()

    hilos = [threading.Thread(target=escribir, args=(i,)) for i in range(8)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert errores == []
    assert len(db.listar_registro(principal)) == 8 * 25
    principal.close()
