"""Crea una base de datos demo con datos inventados. Uso: python -m app.datos_demo"""

import argparse
import sqlite3
import sys
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path

from app import config, db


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


def main(argv: Sequence[str] | None = None, entorno: Mapping[str, str] | None = None, hoy: date | None = None) -> int:
    parser = argparse.ArgumentParser(description="Crea la base de datos demo (borra la anterior, salvo con --si-falta).")
    parser.add_argument("--si-falta", action="store_true", help="solo la crea si no existe (para el arranque de Docker)")
    args = parser.parse_args(argv)
    ruta = config.ruta_db(entorno)
    if args.si_falta and ruta.exists():
        print(f"La base {ruta} ya existe: no se toca.")
        return 0
    crear_base_demo(ruta, hoy or date.today())
    print(f"Base demo creada en {ruta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
