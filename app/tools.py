"""Herramientas del modelo. El cliente sale del contexto de sesión, nunca de los argumentos.

El modelo no tiene ninguna herramienta para aprobar o rechazar: la decisión es un endpoint aparte.
"""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from chromadb.api.models.Collection import Collection

from app import cambios, db, rag

MAX_DETALLE = 200


def ahora_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass(frozen=True)
class Contexto:
    """Lo que las herramientas necesitan y el modelo no controla."""

    conn: sqlite3.Connection
    coleccion: Collection
    embebedor: rag.Embebedor
    cliente_id: int
    umbral: float = rag.UMBRAL_DISTANCIA
    ahora: Callable[[], str] = field(default=ahora_iso)
    hoy: Callable[[], date] = field(default=date.today)


@dataclass(frozen=True)
class ResultadoHerramienta:
    texto: str
    fuentes: list[str] = field(default_factory=list)
    es_error: bool = False


# Ninguna herramienta tiene `cliente_id` en su esquema: el modelo no puede elegirlo.
HERRAMIENTAS: list[dict[str, Any]] = [
    {
        "name": "buscar_documentos",
        "description": (
            "Busca en los documentos de la tienda (lavado, tallas, cambios). "
            "Devuelve fragmentos con su fuente. Si no devuelve nada, no hay respuesta en los documentos."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"pregunta": {"type": "string", "description": "La duda del cliente."}},
            "required": ["pregunta"],
        },
    },
    {
        "name": "consultar_pedido",
        "description": "Consulta el estado de un pedido del cliente actual por su número.",
        "input_schema": {
            "type": "object",
            "properties": {"pedido_id": {"type": "integer", "description": "Número de pedido."}},
            "required": ["pedido_id"],
        },
    },
    {
        "name": "consultar_solicitud",
        "description": (
            "Consulta el estado (pendiente, aprobada o rechazada) de las solicitudes de cambio de talla "
            "de un pedido del cliente actual. Solo lectura."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"pedido_id": {"type": "integer", "description": "Número de pedido."}},
            "required": ["pedido_id"],
        },
    },
    {
        "name": "solicitar_cambio_talla",
        "description": (
            "Crea una solicitud de cambio de talla para un pedido del cliente actual. "
            "Comprueba la política (pedido entregado, 30 días o menos). La solicitud queda pendiente: "
            "una persona del equipo la aprueba o la rechaza; esta herramienta no puede aprobarla."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "pedido_id": {"type": "integer", "description": "Número de pedido."},
                "talla_nueva": {"type": "string", "enum": list(cambios.TALLAS)},
            },
            "required": ["pedido_id", "talla_nueva"],
        },
    },
]

NO_ENCONTRADO = "No se encontró el pedido {} para este cliente."


def _error(texto: str) -> ResultadoHerramienta:
    return ResultadoHerramienta(texto, es_error=True)


def _registrar(ctx: Contexto, accion: str, detalle: str) -> None:
    """Deja constancia en `registro`, con el detalle recortado (puede venir del modelo)."""
    db.insertar_registro(ctx.conn, ctx.ahora(), ctx.cliente_id, accion, detalle[:MAX_DETALLE])


def _pedido_id(argumentos: dict[str, Any]) -> int | ResultadoHerramienta:
    pedido_id = argumentos.get("pedido_id")
    if isinstance(pedido_id, bool) or not isinstance(pedido_id, int):
        return _error("El número de pedido debe ser un entero.")
    if not 1 <= pedido_id <= db.ID_MAXIMO:
        return _error("El número de pedido no es válido.")
    return pedido_id


def _pedido_propio(ctx: Contexto, pedido_id: int, operacion: str) -> sqlite3.Row | None:
    """Pedido del cliente de la sesión. Si no lo es, se registra si era ajeno o inexistente.

    Al modelo le llega lo mismo en los dos casos: no se revela si el pedido existe.
    """
    pedido = db.obtener_pedido(ctx.conn, pedido_id, ctx.cliente_id)
    if pedido is None:
        accion = "pedido_ajeno" if db.existe_pedido(ctx.conn, pedido_id) else "pedido_inexistente"
        _registrar(ctx, accion, f"{operacion} pedido {pedido_id}")
    return pedido


def buscar_documentos(argumentos: dict[str, Any], ctx: Contexto) -> ResultadoHerramienta:
    pregunta = argumentos.get("pregunta")
    if not isinstance(pregunta, str) or not pregunta.strip():
        return _error("Falta la pregunta.")
    resultados = rag.buscar(pregunta, ctx.coleccion, ctx.embebedor, umbral=ctx.umbral)
    if not resultados:
        return ResultadoHerramienta("Los documentos no contienen información sobre esto.")
    texto = "\n\n".join(f"[{r.fragmento.id}]\n{r.fragmento.texto}" for r in resultados)
    return ResultadoHerramienta(texto, fuentes=rag.formatear_fuentes(resultados))


def consultar_pedido(argumentos: dict[str, Any], ctx: Contexto) -> ResultadoHerramienta:
    pedido_id = _pedido_id(argumentos)
    if isinstance(pedido_id, ResultadoHerramienta):
        return pedido_id
    pedido = _pedido_propio(ctx, pedido_id, "consultar_pedido")
    if pedido is None:
        return _error(NO_ENCONTRADO.format(pedido_id))
    datos = {k: pedido[k] for k in ("id", "producto", "talla", "estado", "fecha_entrega")}
    return ResultadoHerramienta(json.dumps(datos, ensure_ascii=False))


def consultar_solicitud(argumentos: dict[str, Any], ctx: Contexto) -> ResultadoHerramienta:
    pedido_id = _pedido_id(argumentos)
    if isinstance(pedido_id, ResultadoHerramienta):
        return pedido_id
    if _pedido_propio(ctx, pedido_id, "consultar_solicitud") is None:
        return _error(NO_ENCONTRADO.format(pedido_id))
    solicitudes = db.listar_solicitudes_de_pedido(ctx.conn, pedido_id)
    if not solicitudes:
        return ResultadoHerramienta("Este pedido no tiene solicitudes de cambio.")
    datos = [
        {"solicitud_id": f["id"], "talla_nueva": f["talla_nueva"], "estado": f["estado"], "creada_en": f["creada_en"]}
        for f in solicitudes
    ]
    return ResultadoHerramienta(json.dumps(datos, ensure_ascii=False))


def solicitar_cambio_talla(argumentos: dict[str, Any], ctx: Contexto) -> ResultadoHerramienta:
    pedido_id = _pedido_id(argumentos)
    if isinstance(pedido_id, ResultadoHerramienta):
        return pedido_id
    talla_nueva = argumentos.get("talla_nueva")
    if not isinstance(talla_nueva, str) or not talla_nueva.strip():
        return _error("Falta la talla nueva.")
    talla_nueva = talla_nueva.strip().upper()
    pedido = _pedido_propio(ctx, pedido_id, "solicitar_cambio_talla")
    if pedido is None:
        return _error(NO_ENCONTRADO.format(pedido_id))
    activa = db.solicitud_activa_de_pedido(ctx.conn, pedido_id) is not None
    motivo = cambios.motivo_de_rechazo(
        pedido["estado"], pedido["fecha_entrega"], pedido["talla"], talla_nueva, ctx.hoy(), activa
    )
    if motivo is None:
        try:
            solicitud_id = db.insertar_solicitud(ctx.conn, pedido_id, talla_nueva, ctx.ahora())
        except sqlite3.IntegrityError:
            # Solo es una carrera si ya existe una solicitud activa (índice único); otro fallo se propaga.
            if db.solicitud_activa_de_pedido(ctx.conn, pedido_id) is None:
                raise
            motivo = "Ya hay una solicitud de cambio para este pedido."
    if motivo is not None:
        _registrar(ctx, "cambio_rechazado", f"pedido {pedido_id}: {motivo}")
        return _error(motivo)
    _registrar(
        ctx, "solicitud_creada",
        f"solicitud {solicitud_id}, pedido {pedido_id}, talla {pedido['talla']} -> {talla_nueva}",
    )
    resultado = {
        "solicitud_id": solicitud_id,
        "estado": "pendiente",
        "mensaje": "Solicitud creada. Una persona del equipo la revisará.",
    }
    return ResultadoHerramienta(json.dumps(resultado, ensure_ascii=False))


_EJECUTORES: dict[str, Callable[[dict[str, Any], Contexto], ResultadoHerramienta]] = {
    "buscar_documentos": buscar_documentos,
    "consultar_pedido": consultar_pedido,
    "consultar_solicitud": consultar_solicitud,
    "solicitar_cambio_talla": solicitar_cambio_talla,
}


def ejecutar_herramienta(
    nombre: str, argumentos: dict[str, Any], ctx: Contexto
) -> ResultadoHerramienta:
    ejecutor = _EJECUTORES.get(nombre)
    if ejecutor is None:
        _registrar(ctx, "herramienta_desconocida", nombre)
        return _error(f"Herramienta desconocida: {nombre}.")
    return ejecutor(argumentos, ctx)
