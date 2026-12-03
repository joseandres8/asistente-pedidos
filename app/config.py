"""Variables de entorno. Se leen al usarlas, no al importar, para que los tests no necesiten claves."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ADMIN_TOKEN_MIN = 32  # protege el único endpoint que aprueba cambios y no hay límite de intentos


class ErrorConfig(RuntimeError):
    pass


@dataclass(frozen=True)
class Config:
    modelo: str
    api_key: str = field(repr=False)  # repr=False: que un log o un traceback no filtre secretos
    admin_token: str = field(repr=False)
    ruta_db: Path = RAIZ / "data" / "rampa.db"
    carpeta_documentos: Path = RAIZ / "data" / "documentos"
    ruta_chroma: Path = RAIZ / "data" / "chroma"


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


def cargar_config(entorno: Mapping[str, str] | None = None) -> Config:
    entorno = os.environ if entorno is None else entorno
    return Config(
        modelo=_obligatoria(entorno, "ANTHROPIC_MODEL"),
        api_key=_obligatoria(entorno, "ANTHROPIC_API_KEY"),
        admin_token=_admin_token(entorno),
    )
