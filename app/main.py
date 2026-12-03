import logging
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from functools import cache
from typing import Annotated

import anthropic
from chromadb.api.models.Collection import Collection
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app import agent, db, rag, tools
from app.config import Config, cargar_config

log = logging.getLogger("rampa")


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
    """Falla al arrancar si falta configuración y deja el índice listo antes de la primera petición."""
    _coleccion_indexada(obtener_config())
    yield


app = FastAPI(title="Asistente de pedidos", lifespan=ciclo_de_vida)


@app.get("/salud")
def salud() -> dict[str, str]:
    return {"estado": "ok"}


# --- Dependencias: los tests las sustituyen con app.dependency_overrides ---


@cache
def obtener_config() -> Config:
    load_dotenv()
    return cargar_config()


def obtener_conn(config: Annotated[Config, Depends(obtener_config)]) -> Iterator[sqlite3.Connection]:
    conn = db.conectar(config.ruta_db)  # una conexión por petición: SQLite no es seguro entre hilos
    try:
        yield conn
    finally:
        conn.close()


@cache
def _coleccion_indexada(config: Config) -> Collection:
    coleccion = rag.abrir_coleccion(config.ruta_chroma)
    rag.indexar(config.carpeta_documentos, coleccion, rag.embeber_con_fastembed)
    return coleccion


def obtener_coleccion(config: Annotated[Config, Depends(obtener_config)]) -> Collection:
    return _coleccion_indexada(config)


def obtener_embebedor() -> rag.Embebedor:
    return rag.embeber_con_fastembed


def obtener_umbral() -> float:
    return rag.UMBRAL_DISTANCIA


@cache
def _cliente_anthropic(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key)


def obtener_cliente_llm(config: Annotated[Config, Depends(obtener_config)]) -> agent.ClienteLLM:
    return _cliente_anthropic(config.api_key)


# --- Endpoint ---


class PeticionChat(BaseModel):
    mensaje: str = Field(min_length=1, max_length=2000)


class RespuestaChat(BaseModel):
    respuesta: str
    fuentes: list[str]


@app.post("/chat")
def chat(
    peticion: PeticionChat,
    # X-Cliente-Id simula un usuario autenticado. No es autenticación real.
    x_cliente_id: Annotated[int, Header(ge=1, le=db.ID_MAXIMO)],
    config: Annotated[Config, Depends(obtener_config)],
    conn: Annotated[sqlite3.Connection, Depends(obtener_conn)],
    coleccion: Annotated[Collection, Depends(obtener_coleccion)],
    embebedor: Annotated[rag.Embebedor, Depends(obtener_embebedor)],
    umbral: Annotated[float, Depends(obtener_umbral)],
    cliente_llm: Annotated[agent.ClienteLLM, Depends(obtener_cliente_llm)],
) -> RespuestaChat:
    if not db.existe_cliente(conn, x_cliente_id):
        db.insertar_registro(
            conn, datetime.now().isoformat(timespec="seconds"), x_cliente_id, "cliente_desconocido", None
        )
        raise HTTPException(status_code=401, detail="Cliente no válido.")
    ctx = tools.Contexto(conn, coleccion, embebedor, x_cliente_id, umbral=umbral)
    try:
        resultado = agent.responder(peticion.mensaje, ctx, cliente_llm, config.modelo)
    except anthropic.APIError as error:
        # Sin esto, una clave inválida o una caída solo se ven como un 502. Nunca se registra el contenido.
        log.error("Falla la API de Anthropic: %s (estado %s)", type(error).__name__, getattr(error, "status_code", None))
        raise HTTPException(status_code=502, detail="El asistente no está disponible ahora.")
    return RespuestaChat(respuesta=resultado.texto, fuentes=resultado.fuentes)
