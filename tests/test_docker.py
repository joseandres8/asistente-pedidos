"""Comprobaciones estáticas del Dockerfile. No construyen la imagen (en esta sesión no hay motor de Docker):
la construcción real la comprueba el workflow de CI."""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def dockerfile() -> str:
    return (RAIZ / "Dockerfile").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def dockerignore() -> list[str]:
    return [l.strip() for l in (RAIZ / ".dockerignore").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]


def _instrucciones(dockerfile: str) -> list[str]:
    """Una instrucción por elemento, uniendo las líneas de continuación (las que terminan en una barra invertida)."""
    lineas = [l.rstrip() for l in dockerfile.splitlines() if l.strip() and not l.strip().startswith("#")]
    instrucciones: list[str] = []
    actual = ""
    for linea in lineas:
        actual += (" " if actual else "") + linea.strip().rstrip("\\").strip()
        if not linea.endswith("\\"):
            instrucciones.append(actual)
            actual = ""
    return instrucciones


def test_usa_python_3_14(dockerfile: str) -> None:
    assert re.search(r"^FROM python:3\.14", dockerfile, re.MULTILINE)


def test_no_lleva_secretos_en_variables_de_entorno(dockerfile: str) -> None:
    entorno = " ".join(l for l in _instrucciones(dockerfile) if l.startswith(("ENV", "ARG")) or "=" in l)
    assert not re.search(r"(API_KEY|ADMIN_TOKEN|SECRET|PASSWORD)", entorno, re.IGNORECASE)


def test_no_copia_todo_el_contexto(dockerfile: str) -> None:
    assert not re.search(r"^COPY\s+\.\s", dockerfile, re.MULTILINE)  # podría colar un .env
    copiado = re.findall(r"^COPY\s+(\S+)", dockerfile, re.MULTILINE)
    assert set(copiado) == {"requirements.txt", "app", "data/documentos"}


def test_corre_sin_privilegios(dockerfile: str) -> None:
    usuarios = re.findall(r"^USER\s+(\S+)", dockerfile, re.MULTILINE)
    assert usuarios and usuarios[-1] not in {"root", "0"}


def test_datos_en_un_volumen_y_rutas_por_entorno(dockerfile: str) -> None:
    assert re.search(r"^VOLUME\s+/datos", dockerfile, re.MULTILINE)
    for variable in ("RAMPA_DB=/datos/", "RAMPA_CHROMA=/datos/", "FASTEMBED_CACHE_PATH=/datos/"):
        assert variable in dockerfile


def test_el_usuario_puede_escribir_donde_las_librerias_guardan_su_cache(dockerfile: str) -> None:
    """Regresión: con `--home-dir /nonexistent --no-create-home` el arranque fallaba al descargar el modelo
    (Hugging Face escribe en ~/.cache). Solo se vio arrancando el contenedor de verdad."""
    assert "/nonexistent" not in dockerfile and "--no-create-home" not in dockerfile
    assert "--create-home" in dockerfile
    assert "HF_HOME=/datos/" in dockerfile  # la caché de Hugging Face, en el volumen escribible


def test_tiene_healthcheck_con_periodo_de_gracia(dockerfile: str) -> None:
    assert "HEALTHCHECK" in dockerfile and "/salud" in dockerfile
    assert int(re.search(r"--start-period=(\d+)s", dockerfile).group(1)) >= 120


def test_arranca_un_solo_proceso_y_no_recrea_la_base(dockerfile: str) -> None:
    cmd = next(l for l in _instrucciones(dockerfile) if l.startswith("CMD"))
    assert "datos_demo --si-falta" in cmd and "uvicorn app.main:app" in cmd
    assert "--workers" not in cmd  # los límites de uso son en memoria


def test_dockerignore_deja_fuera_secretos_y_datos_locales(dockerignore: list[str]) -> None:
    for excluido in (".env", ".env.*", ".git", "data/*.db", "data/chroma", ".venv"):
        assert excluido in dockerignore


def test_los_requisitos_tienen_rangos() -> None:
    lineas = [l.strip() for l in (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert lineas and all(">=" in l and "<" in l for l in lineas)
    assert any(l.startswith("mcp>=2") for l in lineas)  # la API 2.x es distinta de la 1.x
