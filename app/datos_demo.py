"""Crea una base de datos demo con datos inventados. Uso: python -m app.datos_demo"""

import sqlite3
from datetime import date, timedelta
from pathlib import Path

from app import db

RUTA_POR_DEFECTO = Path("data/rampa.db")

CLIENTES: list[tuple[int, str]] = [
    (1, "Ana Ruiz"),
    (2, "Bruno Sanz"),
    (3, "Carla Gil"),
]

# (id, cliente_id, producto, talla, estado, días respecto a hoy o None)
# Negativo = entregado hace N días; positivo = entrega estimada dentro de N días.
PEDIDOS: list[tuple[int, int, str, str, str, int | None]] = [
    (1040, 1, "Maillot Pro", "M", "entregado", -45),  # fuera de plazo de cambio
    (1041, 1, "Culotte Endurance", "S", "entregado", -30),  # justo en el límite
    (1042, 1, "Maillot Classic", "L", "entregado", -10),  # caso de la especificación
    (1043, 2, "Chaqueta Viento", "M", "enviado", 3),
    (1044, 2, "Guantes Verano", "L", "preparando", None),
    (1045, 2, "Maillot Pro", "XL", "entregado", -5),
    (1046, 3, "Culotte Endurance", "M", "cancelado", None),
    (1047, 3, "Calcetines Aero", "S", "entregado", -60),
    (1048, 3, "Maillot Classic", "S", "enviado", 2),
    (1049, 1, "Chaleco Térmico", "M", "preparando", None),
]


def fecha_relativa(hoy: date, dias: int | None) -> str | None:
    return None if dias is None else (hoy + timedelta(days=dias)).isoformat()


def generar_datos(conn: sqlite3.Connection, hoy: date) -> None:
    """Inserta clientes y pedidos en una base vacía con el esquema ya creado."""
    for id, nombre in CLIENTES:
        db.insertar_cliente(conn, id, nombre)
    for id, cliente_id, producto, talla, estado, dias in PEDIDOS:
        db.insertar_pedido(
            conn, id, cliente_id, producto, talla, estado, fecha_relativa(hoy, dias)
        )


def crear_base_demo(ruta: Path, hoy: date) -> None:
    """Borra la base si existe y la recrea desde cero (idempotente)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.unlink(missing_ok=True)
    conn = db.conectar(ruta)
    try:
        db.crear_esquema(conn)
        generar_datos(conn, hoy)
    finally:
        conn.close()


if __name__ == "__main__":
    crear_base_demo(RUTA_POR_DEFECTO, date.today())
    print(f"Base demo creada en {RUTA_POR_DEFECTO}")
