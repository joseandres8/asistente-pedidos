"""Variables de entorno. Se leen al usarlas, no al importar, para que los tests no necesiten claves."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from app.db import ID_MAXIMO
from app.limites import ConfigLimites

RAIZ = Path(__file__).resolve().parent.parent
ADMIN_TOKEN_MIN = 32  # protege el único endpoint que aprueba cambios y no hay límite de intentos


RUTA_DB_DEFECTO = RAIZ / "data" / "rampa.db"
RUTA_CHROMA_DEFECTO = RAIZ / "data" / "chroma"
CARPETA_DOCUMENTOS_DEFECTO = RAIZ / "data" / "documentos"


class ErrorConfig(RuntimeError):
    pass


@dataclass(frozen=True)
class Config:
    modelo: str
    api_key: str = field(repr=False)  # repr=False: que un log o un traceback no filtre secretos
    admin_token: str = field(repr=False)
    ruta_db: Path = RUTA_DB_DEFECTO
    carpeta_documentos: Path = CARPETA_DOCUMENTOS_DEFECTO
    ruta_chroma: Path = RUTA_CHROMA_DEFECTO
    limites: ConfigLimites = field(default_factory=ConfigLimites)


@dataclass(frozen=True)
class ConfigMCP:
    """El servidor MCP no llama a Anthropic: no necesita ni la clave de la API ni el token de administración."""

    cliente_id: int
    ruta_db: Path = RUTA_DB_DEFECTO
    carpeta_documentos: Path = CARPETA_DOCUMENTOS_DEFECTO
    ruta_chroma: Path = RUTA_CHROMA_DEFECTO


def _obligatoria(entorno: Mapping[str, str], nombre: str) -> str:
    valor = entorno.get(nombre, "").strip()
    if not valor:
        raise ErrorConfig(f"Falta la variable de entorno {nombre}.")
    return valor


def _admin_token(entorno: Mapping[str, str]) -> str:
    token = _obligatoria(entorno, "ADMIN_TOKEN")
    if len(token) < ADMIN_TOKEN_MIN:
        raise ErrorConfig(f"ADMIN_TOKEN debe tener al menos {ADMIN_TOKEN_MIN} caracteres.")
    return token


def _entero_positivo(entorno: Mapping[str, str], nombre: str, defecto: int) -> int:
    texto = entorno.get(nombre, "").strip()
    if not texto:
        return defecto
    if not texto.isdigit() or int(texto) < 1:
        raise ErrorConfig(f"{nombre} debe ser un entero positivo.")
    return int(texto)


def _limites(entorno: Mapping[str, str]) -> ConfigLimites:
    base = ConfigLimites()
    return ConfigLimites(
        peticiones_por_minuto=_entero_positivo(entorno, "LIMITE_PETICIONES_MIN", base.peticiones_por_minuto),
        tokens_dia_cliente=_entero_positivo(entorno, "LIMITE_TOKENS_DIA_CLIENTE", base.tokens_dia_cliente),
        tokens_dia_total=_entero_positivo(entorno, "LIMITE_TOKENS_DIA_TOTAL", base.tokens_dia_total),
        fallos_max=_entero_positivo(entorno, "LIMITE_FALLOS_MAX", base.fallos_max),
    )


def _ruta(entorno: Mapping[str, str], nombre: str, defecto: Path) -> Path:
    """Ruta opcional por entorno (por ejemplo, un volumen de Docker)."""
    valor = entorno.get(nombre, "").strip()
    return Path(valor) if valor else defecto


def ruta_db(entorno: Mapping[str, str] | None = None) -> Path:
    """Ruta de la base de datos: RAMPA_DB si está definida, y si no data/rampa.db junto al proyecto."""
    return _ruta(os.environ if entorno is None else entorno, "RAMPA_DB", RUTA_DB_DEFECTO)


def cargar_config(entorno: Mapping[str, str] | None = None) -> Config:
    entorno = os.environ if entorno is None else entorno
    return Config(
        modelo=_obligatoria(entorno, "ANTHROPIC_MODEL"),
        api_key=_obligatoria(entorno, "ANTHROPIC_API_KEY"),
        admin_token=_admin_token(entorno),
        ruta_db=_ruta(entorno, "RAMPA_DB", RUTA_DB_DEFECTO),
        ruta_chroma=_ruta(entorno, "RAMPA_CHROMA", RUTA_CHROMA_DEFECTO),
        limites=_limites(entorno),
    )


def cargar_config_mcp(entorno: Mapping[str, str] | None = None) -> ConfigMCP:
    """El cliente lo fija la configuración (MCP_CLIENTE_ID); nunca es un parámetro de las herramientas."""
    entorno = os.environ if entorno is None else entorno
    texto = _obligatoria(entorno, "MCP_CLIENTE_ID")
    if not texto.isdigit() or not 1 <= int(texto) <= ID_MAXIMO:
        raise ErrorConfig(f"MCP_CLIENTE_ID debe ser un entero entre 1 y {ID_MAXIMO}.")
    return ConfigMCP(
        cliente_id=int(texto),
        ruta_db=_ruta(entorno, "RAMPA_DB", RUTA_DB_DEFECTO),
        ruta_chroma=_ruta(entorno, "RAMPA_CHROMA", RUTA_CHROMA_DEFECTO),
    )
