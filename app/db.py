"""Acceso a SQLite. Todo el SQL del proyecto vive aquí y siempre con parámetros."""

import sqlite3
from pathlib import Path

# Ids como enteros de 32 bits: más allá, SQLite lanza OverflowError al enlazar el parámetro.
ID_MAXIMO = 2**31 - 1

ESQUEMA = """
CREATE TABLE IF NOT EXISTS clientes (
    id     INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pedidos (
    id            INTEGER PRIMARY KEY,
    cliente_id    INTEGER NOT NULL REFERENCES clientes(id),
    producto      TEXT NOT NULL,
    talla         TEXT NOT NULL,
    estado        TEXT NOT NULL
                  CHECK (estado IN ('preparando', 'enviado', 'entregado', 'cancelado')),
    fecha_entrega TEXT  -- ISO: real si entregado, estimada si enviado, NULL si no
);

CREATE TABLE IF NOT EXISTS solicitudes (
    id          INTEGER PRIMARY KEY,
    pedido_id   INTEGER NOT NULL REFERENCES pedidos(id),
    talla_nueva TEXT NOT NULL,
    estado      TEXT NOT NULL DEFAULT 'pendiente'
                CHECK (estado IN ('pendiente', 'aprobada', 'rechazada')),
    creada_en   TEXT NOT NULL
);

-- Una sola solicitud activa por pedido, garantizado por la base aunque lleguen dos peticiones a la vez.
CREATE UNIQUE INDEX IF NOT EXISTS una_solicitud_activa_por_pedido
    ON solicitudes (pedido_id) WHERE estado IN ('pendiente', 'aprobada');

-- Sin FK en cliente_id: hay que poder registrar intentos con ids inexistentes.
CREATE TABLE IF NOT EXISTS registro (
    id         INTEGER PRIMARY KEY,
    fecha      TEXT NOT NULL,
    cliente_id INTEGER,
    accion     TEXT NOT NULL,
    detalle    TEXT
);
"""


def conectar(ruta: Path | str) -> sqlite3.Connection:
    """Abre la base con claves foráneas activas y filas accesibles por nombre."""
    conn = sqlite3.connect(ruta)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def crear_esquema(conn: sqlite3.Connection) -> None:
    conn.executescript(ESQUEMA)


def listar_tablas(conn: sqlite3.Connection) -> list[str]:
    filas = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = ? ORDER BY name", ("table",)
    ).fetchall()
    return [fila["name"] for fila in filas]


def insertar_cliente(conn: sqlite3.Connection, id: int, nombre: str) -> None:
    with conn:
        conn.execute("INSERT INTO clientes (id, nombre) VALUES (?, ?)", (id, nombre))


def insertar_pedido(
    conn: sqlite3.Connection,
    id: int,
    cliente_id: int,
    producto: str,
    talla: str,
    estado: str,
    fecha_entrega: str | None,
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO pedidos (id, cliente_id, producto, talla, estado, fecha_entrega)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (id, cliente_id, producto, talla, estado, fecha_entrega),
        )


def listar_clientes(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT id, nombre FROM clientes ORDER BY id").fetchall()


def listar_pedidos(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, cliente_id, producto, talla, estado, fecha_entrega"
        " FROM pedidos ORDER BY id"
    ).fetchall()


def obtener_pedido(
    conn: sqlite3.Connection, pedido_id: int, cliente_id: int
) -> sqlite3.Row | None:
    """Devuelve el pedido solo si es del cliente. Ajeno e inexistente dan lo mismo: None."""
    return conn.execute(
        "SELECT id, cliente_id, producto, talla, estado, fecha_entrega"
        " FROM pedidos WHERE id = ? AND cliente_id = ?",
        (pedido_id, cliente_id),
    ).fetchone()


def existe_cliente(conn: sqlite3.Connection, cliente_id: int) -> bool:
    fila = conn.execute("SELECT 1 FROM clientes WHERE id = ?", (cliente_id,)).fetchone()
    return fila is not None


def insertar_registro(
    conn: sqlite3.Connection,
    fecha: str,
    cliente_id: int | None,
    accion: str,
    detalle: str | None = None,
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO registro (fecha, cliente_id, accion, detalle) VALUES (?, ?, ?, ?)",
            (fecha, cliente_id, accion, detalle),
        )


def listar_registro(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, fecha, cliente_id, accion, detalle FROM registro ORDER BY id"
    ).fetchall()


def existe_pedido(conn: sqlite3.Connection, pedido_id: int) -> bool:
    """Solo para el registro: distingue pedido ajeno de inexistente. Nunca se muestra al modelo."""
    fila = conn.execute("SELECT 1 FROM pedidos WHERE id = ?", (pedido_id,)).fetchone()
    return fila is not None


def insertar_solicitud(
    conn: sqlite3.Connection, pedido_id: int, talla_nueva: str, creada_en: str
) -> int:
    """Crea una solicitud en estado pendiente (valor por defecto) y devuelve su id."""
    with conn:
        cursor = conn.execute(
            "INSERT INTO solicitudes (pedido_id, talla_nueva, creada_en) VALUES (?, ?, ?)",
            (pedido_id, talla_nueva, creada_en),
        )
    return int(cursor.lastrowid)  # type: ignore[arg-type]


def obtener_solicitud(conn: sqlite3.Connection, solicitud_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, pedido_id, talla_nueva, estado, creada_en FROM solicitudes WHERE id = ?",
        (solicitud_id,),
    ).fetchone()


def solicitud_activa_de_pedido(conn: sqlite3.Connection, pedido_id: int) -> sqlite3.Row | None:
    """Pendiente o aprobada. Una rechazada no cuenta: se puede volver a pedir."""
    return conn.execute(
        "SELECT id, pedido_id, talla_nueva, estado, creada_en FROM solicitudes"
        " WHERE pedido_id = ? AND estado IN ('pendiente', 'aprobada') ORDER BY id LIMIT 1",
        (pedido_id,),
    ).fetchone()


def decidir_solicitud(conn: sqlite3.Connection, solicitud_id: int, aprobar: bool) -> bool:
    """Aprueba o rechaza solo si sigue pendiente. Devuelve False si no se pudo decidir."""
    estado = "aprobada" if aprobar else "rechazada"
    with conn:
        cursor = conn.execute(
            "UPDATE solicitudes SET estado = ? WHERE id = ? AND estado = 'pendiente'",
            (estado, solicitud_id),
        )
    return cursor.rowcount == 1


def listar_solicitudes(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT id, pedido_id, talla_nueva, estado, creada_en FROM solicitudes ORDER BY id"
    ).fetchall()


def listar_solicitudes_de_pedido(conn: sqlite3.Connection, pedido_id: int) -> list[sqlite3.Row]:
    """Solicitudes de un pedido. Quien llama debe haber comprobado antes que el pedido es del cliente."""
    return conn.execute(
        "SELECT id, pedido_id, talla_nueva, estado, creada_en FROM solicitudes"
        " WHERE pedido_id = ? ORDER BY id",
        (pedido_id,),
    ).fetchall()
