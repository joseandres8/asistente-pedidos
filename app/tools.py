"""Herramientas del modelo. El cliente sale del contexto de sesión, nunca de los argumentos."""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from chromadb.api.models.Collection import Collection

from app import db, rag


def _ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass(frozen=True)
class Contexto:
    """Lo que las herramientas necesitan y el modelo no controla."""

    conn: sqlite3.Connection
    coleccion: Collection
    embebedor: rag.Embebedor
    cliente_id: int
    umbral: float = rag.UMBRAL_DISTANCIA
    ahora: Callable[[], str] = field(default=_ahora)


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
]


def _error(texto: str) -> ResultadoHerramienta:
    return ResultadoHerramienta(texto, es_error=True)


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
    pedido_id = argumentos.get("pedido_id")
    if isinstance(pedido_id, bool) or not isinstance(pedido_id, int):
        return _error("El número de pedido debe ser un entero.")
    if not 1 <= pedido_id <= db.ID_MAXIMO:
        return _error("El número de pedido no es válido.")
    pedido = db.obtener_pedido(ctx.conn, pedido_id, ctx.cliente_id)
    if pedido is None:
        # Ajeno e inexistente se tratan igual: no se revela si el pedido existe.
        db.insertar_registro(
            ctx.conn, ctx.ahora(), ctx.cliente_id, "pedido_no_disponible", f"pedido {pedido_id}"
        )
        return _error(f"No se encontró el pedido {pedido_id} para este cliente.")
    datos = {k: pedido[k] for k in ("id", "producto", "talla", "estado", "fecha_entrega")}
    return ResultadoHerramienta(json.dumps(datos, ensure_ascii=False))


_EJECUTORES: dict[str, Callable[[dict[str, Any], Contexto], ResultadoHerramienta]] = {
    "buscar_documentos": buscar_documentos,
    "consultar_pedido": consultar_pedido,
}


def ejecutar_herramienta(
    nombre: str, argumentos: dict[str, Any], ctx: Contexto
) -> ResultadoHerramienta:
    ejecutor = _EJECUTORES.get(nombre)
    if ejecutor is None:
        db.insertar_registro(ctx.conn, ctx.ahora(), ctx.cliente_id, "herramienta_desconocida", nombre)
        return _error(f"Herramienta desconocida: {nombre}.")
    return ejecutor(argumentos, ctx)
