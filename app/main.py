import hmac
import logging
import sqlite3
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from functools import cache
from typing import Annotated

import anthropic
from chromadb.api.models.Collection import Collection
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Path, Request
from pydantic import BaseModel, Field, StrictBool

from app import agent, db, rag, tools
from app.config import Config, cargar_config
from app.limites import ConfigLimites, LimiteSuperado, Limitador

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


TIMEOUT_API_S = 60.0  # el valor por defecto del SDK son 10 minutos: una llamada colgada ocuparía un hilo


@cache
def _cliente_anthropic(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_API_S)


def obtener_cliente_llm(config: Annotated[Config, Depends(obtener_config)]) -> agent.ClienteLLM:
    return _cliente_anthropic(config.api_key)


@cache
def _limitador(limites: ConfigLimites) -> Limitador:
    return Limitador(limites)


def obtener_limitador(config: Annotated[Config, Depends(obtener_config)]) -> Limitador:
    return _limitador(config.limites)


def _origen(peticion: Request) -> str:
    # Detrás de un proxy todos los clientes comparten dirección: habría que leer X-Forwarded-For de un proxy de confianza.
    return peticion.client.host if peticion.client else "desconocido"


def _demasiadas(motivo: str, reintentar_en: int) -> HTTPException:
    return HTTPException(status_code=429, detail=motivo, headers={"Retry-After": str(reintentar_en)})


# --- Endpoint ---


class PeticionChat(BaseModel):
    mensaje: str = Field(min_length=1, max_length=2000)


class RespuestaChat(BaseModel):
    respuesta: str
    fuentes: list[str]


@app.post("/chat")
def chat(
    peticion: PeticionChat,
    solicitud: Request,
    limitador: Annotated[Limitador, Depends(obtener_limitador)],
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
        # Los ids inexistentes se limitan por origen: sin esto se podría inundar el registro.
        origen = f"cliente:{_origen(solicitud)}"
        espera = limitador.segundos_bloqueado(origen)
        if espera:
            raise _demasiadas("Demasiados intentos con un cliente no válido.", espera)
        limitador.registrar_fallo(origen)
        db.insertar_registro(
            conn, tools.ahora_iso(), x_cliente_id, "cliente_desconocido", None
        )
        raise HTTPException(status_code=401, detail="Cliente no válido.")
    try:
        limitador.comprobar_peticion(x_cliente_id)
    except LimiteSuperado as superado:
        log.warning("Límite de uso superado por el cliente %s: %s", x_cliente_id, superado.motivo)
        raise _demasiadas(superado.motivo, superado.reintentar_en)
    ctx = tools.Contexto(conn, coleccion, embebedor, x_cliente_id, umbral=umbral)
    try:
        resultado = agent.responder(peticion.mensaje, ctx, cliente_llm, config.modelo)
    except anthropic.APIError as error:
        # Sin esto, una clave inválida o una caída solo se ven como un 502. Nunca se registra el contenido.
        log.error("Falla la API de Anthropic: %s (estado %s)", type(error).__name__, getattr(error, "status_code", None))
        raise HTTPException(status_code=502, detail="El asistente no está disponible ahora.")
    limitador.registrar_tokens(x_cliente_id, resultado.tokens)
    return RespuestaChat(respuesta=resultado.texto, fuentes=resultado.fuentes)


# --- Decisión sobre las solicitudes: la toma una persona, no el modelo ---


class PeticionDecision(BaseModel):
    aprobar: StrictBool  # estricto: "yes" o 1 no cuentan como aprobación


class RespuestaDecision(BaseModel):
    id: int
    estado: str


def _token_valido(recibido: str | None, esperado: str) -> bool:
    return recibido is not None and hmac.compare_digest(recibido.encode(), esperado.encode())


@app.post("/solicitudes/{solicitud_id}/decision")
def decidir_solicitud(
    solicitud_id: Annotated[int, Path(ge=1, le=db.ID_MAXIMO)],
    peticion: PeticionDecision,
    solicitud_http: Request,
    limitador: Annotated[Limitador, Depends(obtener_limitador)],
    config: Annotated[Config, Depends(obtener_config)],
    conn: Annotated[sqlite3.Connection, Depends(obtener_conn)],
    x_admin_token: Annotated[str | None, Header()] = None,
) -> RespuestaDecision:
    # Primero la autenticación: sin token válido no se revela ni si la solicitud existe.
    # Bloqueado un origen tras varios fallos, se rechaza todo (incluso el token correcto): si no,
    # quien prueba a ciegas podría seguir adivinando. Mientras dura el bloqueo no se escribe nada.
    origen = f"token:{_origen(solicitud_http)}"
    espera = limitador.segundos_bloqueado(origen)
    if espera:
        raise _demasiadas("Demasiados intentos con un token no válido.", espera)
    if not _token_valido(x_admin_token, config.admin_token):
        bloqueado_ahora = limitador.registrar_fallo(origen)
        db.insertar_registro(conn, tools.ahora_iso(), None, "decision_denegada", f"solicitud {solicitud_id}")
        if bloqueado_ahora:  # una sola fila por bloqueo, sin guardar la dirección del origen
            db.insertar_registro(conn, tools.ahora_iso(), None, "decision_bloqueada", "demasiados intentos con un token no válido")
        raise HTTPException(status_code=401, detail="Token de administración no válido.")
    limitador.limpiar_fallos(origen)
    solicitud = db.obtener_solicitud(conn, solicitud_id)
    if solicitud is None:
        db.insertar_registro(conn, tools.ahora_iso(), None, "decision_solicitud_inexistente", f"solicitud {solicitud_id}")
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    if not db.decidir_solicitud(conn, solicitud_id, peticion.aprobar):
        db.insertar_registro(
            conn, tools.ahora_iso(), None, "decision_ya_tomada", f"solicitud {solicitud_id} ya estaba {solicitud['estado']}"
        )
        raise HTTPException(status_code=409, detail="La solicitud ya estaba decidida.")
    estado = "aprobada" if peticion.aprobar else "rechazada"
    db.insertar_registro(
        conn, tools.ahora_iso(), None, f"solicitud_{estado}", f"solicitud {solicitud_id}, pedido {solicitud['pedido_id']}"
    )
    return RespuestaDecision(id=solicitud_id, estado=estado)
