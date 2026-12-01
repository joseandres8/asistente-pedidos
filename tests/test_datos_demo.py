from datetime import date
from pathlib import Path

from app import datos_demo, db

HOY = date(2026, 6, 15)


def _pedidos(ruta: Path) -> dict[int, dict[str, object]]:
    conn = db.conectar(ruta)
    try:
        return {fila["id"]: dict(fila) for fila in db.listar_pedidos(conn)}
    finally:
        conn.close()


def test_crea_tres_clientes_y_diez_pedidos(tmp_path: Path) -> None:
    ruta = tmp_path / "demo.db"
    datos_demo.crear_base_demo(ruta, HOY)

    conn = db.conectar(ruta)
    try:
        assert len(db.listar_clientes(conn)) == 3
    finally:
        conn.close()
    pedidos = _pedidos(ruta)
    assert len(pedidos) == 10
    assert {p["cliente_id"] for p in pedidos.values()} == {1, 2, 3}


def test_pedido_1042_entregado_hace_diez_dias(tmp_path: Path) -> None:
    ruta = tmp_path / "demo.db"
    datos_demo.crear_base_demo(ruta, HOY)

    pedido = _pedidos(ruta)[1042]
    assert pedido["estado"] == "entregado"
    assert pedido["fecha_entrega"] == "2026-06-05"


def test_hay_pedidos_dentro_en_limite_y_fuera_de_plazo(tmp_path: Path) -> None:
    ruta = tmp_path / "demo.db"
    datos_demo.crear_base_demo(ruta, HOY)

    entregados = [p for p in _pedidos(ruta).values() if p["estado"] == "entregado"]
    dias = {(HOY - date.fromisoformat(str(p["fecha_entrega"]))).days for p in entregados}
    assert any(d < 30 for d in dias)
    assert 30 in dias
    assert any(d > 30 for d in dias)


def test_solo_entregados_y_enviados_tienen_fecha(tmp_path: Path) -> None:
    ruta = tmp_path / "demo.db"
    datos_demo.crear_base_demo(ruta, HOY)

    for pedido in _pedidos(ruta).values():
        tiene_fecha = pedido["fecha_entrega"] is not None
        assert tiene_fecha == (pedido["estado"] in ("entregado", "enviado"))


def test_ejecutar_dos_veces_no_duplica(tmp_path: Path) -> None:
    ruta = tmp_path / "demo.db"
    datos_demo.crear_base_demo(ruta, HOY)
    datos_demo.crear_base_demo(ruta, HOY)

    assert len(_pedidos(ruta)) == 10
