from datetime import date, timedelta

import pytest

from app import cambios, datos_demo, db

HOY = date(2026, 12, 3)


def _motivo(dias: int | None = 10, estado: str = "entregado", actual: str = "M", nueva: str = "L",
            activa: bool = False, fecha: str | None = None) -> str | None:
    entrega = fecha if fecha is not None else (None if dias is None else (HOY - timedelta(days=dias)).isoformat())
    return cambios.motivo_de_rechazo(estado, entrega, actual, nueva, HOY, activa)


def test_cambio_valido() -> None:
    assert _motivo() is None


@pytest.mark.parametrize("dias", [0, 1, 29, 30])
def test_dentro_de_plazo_incluido_el_dia_30(dias: int) -> None:
    assert _motivo(dias=dias) is None


@pytest.mark.parametrize("dias", [31, 45, 365])
def test_fuera_de_plazo(dias: int) -> None:
    assert "30 días" in (_motivo(dias=dias) or "")


@pytest.mark.parametrize("estado", ["preparando", "enviado", "cancelado"])
def test_solo_pedidos_entregados(estado: str) -> None:
    assert "entregados" in (_motivo(estado=estado, dias=None) or "")


@pytest.mark.parametrize("fecha", [None, "", "no-es-fecha", "2027-01-01"])
def test_entregado_sin_fecha_valida_o_futura(fecha: str | None) -> None:
    assert "fecha de entrega" in (_motivo(dias=None, fecha=fecha) or "")


@pytest.mark.parametrize("nueva", ["XXL", "m", "", "42", "M; DROP TABLE pedidos"])
def test_talla_invalida(nueva: str) -> None:
    assert "talla debe ser" in (_motivo(nueva=nueva) or "")


def test_misma_talla() -> None:
    assert "misma" in (_motivo(actual="M", nueva="M") or "")


def test_solicitud_activa() -> None:
    assert "Ya hay una solicitud" in (_motivo(activa=True) or "")


def test_con_los_datos_demo_el_limite_es_el_esperado() -> None:
    conn = db.conectar(":memory:")
    db.crear_esquema(conn)
    datos_demo.generar_datos(conn, HOY)
    def motivo(pedido_id: int, cliente_id: int) -> str | None:
        p = db.obtener_pedido(conn, pedido_id, cliente_id)
        return cambios.motivo_de_rechazo(p["estado"], p["fecha_entrega"], p["talla"], "XL", HOY, False)
    assert motivo(1042, 1) is None          # entregado hace 10 días
    assert motivo(1041, 1) is None          # justo 30 días: dentro
    assert "30 días" in motivo(1040, 1)     # 45 días: fuera
    assert "entregados" in motivo(1043, 2)  # enviado
    assert "entregados" in motivo(1046, 3)  # cancelado
    conn.close()
