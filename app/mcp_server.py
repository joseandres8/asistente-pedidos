"""Servidor MCP de solo lectura: expone buscar_documentos y consultar_pedido por stdio.

El cliente lo fija la configuración (MCP_CLIENTE_ID), nunca un argumento de las herramientas. Reutiliza
`tools.ejecutar_herramienta`, así que las comprobaciones (pedido ajeno, rangos, registro) son las de /chat.
No usa la API de Anthropic ni el token de administración, y no abre ningún puerto de red.

Con stdio, la salida estándar es el canal del protocolo: aquí no se debe imprimir nada por stdout al servir.
"""

import argparse
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from typing import Any

from chromadb.api.models.Collection import Collection
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app import db, rag, tools
from app.config import ConfigMCP, ErrorConfig, cargar_config_mcp

log = logging.getLogger("rampa.mcp")
HERRAMIENTAS_EXPUESTAS = ("buscar_documentos", "consultar_pedido")  # solo lectura


def _descripcion(nombre: str) -> str:
    return next(h["description"] for h in tools.HERRAMIENTAS if h["name"] == nombre)


def crear_servidor(
    config: ConfigMCP, coleccion: Collection, embebedor: rag.Embebedor, umbral: float = rag.UMBRAL_DISTANCIA
) -> MCPServer:
    servidor = MCPServer("rampa", instructions="Consulta de documentos y pedidos de la tienda Rampa (solo lectura).")

    def ejecutar(nombre: str, argumentos: dict[str, Any]) -> str:
        # Una conexión por llamada: SQLite no es seguro entre hilos y las herramientas pueden correr en un pool.
        conn = db.conectar(config.ruta_db)
        try:
            ctx = tools.Contexto(conn, coleccion, embebedor, config.cliente_id, umbral=umbral)
            resultado = tools.ejecutar_herramienta(nombre, argumentos, ctx)
        finally:
            conn.close()
        if resultado.es_error:
            raise ToolError(resultado.texto)
        return resultado.texto

    @servidor.tool(name="buscar_documentos", description=_descripcion("buscar_documentos"))
    def buscar_documentos(pregunta: str) -> str:
        return ejecutar("buscar_documentos", {"pregunta": pregunta})

    @servidor.tool(name="consultar_pedido", description=_descripcion("consultar_pedido"))
    def consultar_pedido(pedido_id: int) -> str:
        return ejecutar("consultar_pedido", {"pedido_id": pedido_id})

    return servidor


def _preparar(config: ConfigMCP, embebedor: rag.Embebedor) -> Collection:
    """Comprueba la base y el cliente, e indexa los documentos. Falla con un mensaje claro si algo falta."""
    if not config.ruta_db.exists():
        raise ErrorConfig(f"No existe la base de datos {config.ruta_db}. Créala con: python -m app.datos_demo")
    conn = db.conectar(config.ruta_db)
    try:
        if not db.existe_cliente(conn, config.cliente_id):
            raise ErrorConfig(f"MCP_CLIENTE_ID={config.cliente_id} no existe en la base de datos.")
    finally:
        conn.close()
    coleccion = rag.abrir_coleccion(config.ruta_chroma)
    rag.indexar(config.carpeta_documentos, coleccion, embebedor)
    return coleccion


def main(
    argv: Sequence[str] | None = None, entorno: Mapping[str, str] | None = None,
    embebedor: rag.Embebedor | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Servidor MCP de Rampa (stdio, solo lectura).")
    parser.add_argument("--comprobar", action="store_true", help="comprueba la configuración, indexa y sale (sirve para calentar la caché)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)  # nunca stdout: es el protocolo
    entorno = os.environ if entorno is None else entorno
    try:
        config = cargar_config_mcp(entorno)
        incrustar = embebedor or rag.embeber_con_fastembed
        coleccion = _preparar(config, incrustar)
    except ErrorConfig as error:
        print(f"Configuración no válida: {error}", file=sys.stderr)
        return 2
    if args.comprobar:
        print(f"Configuración correcta: cliente {config.cliente_id}, {coleccion.count()} fragmentos indexados.", file=sys.stderr)
        return 0
    crear_servidor(config, coleccion, incrustar).run("stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
