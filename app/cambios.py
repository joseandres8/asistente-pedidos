"""Reglas de negocio de los cambios de talla. Sin SQL ni modelo: se comprueban en el código."""

from datetime import date

TALLAS = ("S", "M", "L", "XL")
PLAZO_DIAS = 30


def motivo_de_rechazo(
    estado: str,
    fecha_entrega: str | None,
    talla_actual: str,
    talla_nueva: str,
    hoy: date,
    hay_solicitud_activa: bool,
) -> str | None:
    """Devuelve por qué no se puede pedir el cambio, o None si se puede."""
    if estado != "entregado":
        return "Solo se pueden cambiar pedidos entregados."
    try:
        dias = (hoy - date.fromisoformat(fecha_entrega or "")).days
    except ValueError:
        return "No consta una fecha de entrega válida."
    if dias < 0:
        return "No consta una fecha de entrega válida."
    if dias > PLAZO_DIAS:
        return f"Han pasado más de {PLAZO_DIAS} días desde la entrega."
    if talla_nueva not in TALLAS:
        return f"La talla debe ser una de: {', '.join(TALLAS)}."
    if talla_nueva == talla_actual:
        return "La talla nueva es la misma que la actual."
    if hay_solicitud_activa:
        return "Ya hay una solicitud de cambio para este pedido."
    return None
