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


def test_main_crea_la_base_en_la_ruta_del_entorno(tmp_path: Path, capsys) -> None:
    ruta = tmp_path / "datos" / "r.db"
    assert datos_demo.main([], {"RAMPA_DB": str(ruta)}, hoy=HOY) == 0
    assert ruta.exists() and len(_pedidos(ruta)) == 10
    assert str(ruta) in capsys.readouterr().out


def test_main_sin_opciones_recrea_la_base(tmp_path: Path) -> None:
    ruta = tmp_path / "r.db"
    datos_demo.main([], {"RAMPA_DB": str(ruta)}, hoy=HOY)
    conn = db.conectar(ruta)
    db.insertar_registro(conn, "2026-06-15T10:00:00", 1, "x", None)
    conn.close()
    datos_demo.main([], {"RAMPA_DB": str(ruta)}, hoy=HOY)
    conn = db.conectar(ruta)
    try:
        assert db.listar_registro(conn) == []  # se borró y se creó de cero
    finally:
        conn.close()


def test_si_falta_no_toca_una_base_existente(tmp_path: Path, capsys) -> None:
    ruta = tmp_path / "r.db"
    datos_demo.main([], {"RAMPA_DB": str(ruta)}, hoy=HOY)
    conn = db.conectar(ruta)
    db.insertar_registro(conn, "2026-06-15T10:00:00", 1, "conservar", None)
    conn.close()
    assert datos_demo.main(["--si-falta"], {"RAMPA_DB": str(ruta)}, hoy=HOY) == 0
    conn = db.conectar(ruta)
    try:
        assert [f["accion"] for f in db.listar_registro(conn)] == ["conservar"]
    finally:
        conn.close()
    assert "ya existe" in capsys.readouterr().out


def test_si_falta_crea_la_base_si_no_existe(tmp_path: Path) -> None:
    ruta = tmp_path / "nueva.db"
    assert datos_demo.main(["--si-falta"], {"RAMPA_DB": str(ruta)}, hoy=HOY) == 0
    assert ruta.exists()


def test_sin_variable_usa_la_ruta_por_defecto_del_proyecto() -> None:
    from app import config

    assert config.ruta_db({}) == config.RUTA_DB_DEFECTO and config.RUTA_DB_DEFECTO.is_absolute()
