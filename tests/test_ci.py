"""Comprobaciones estáticas del workflow de CI. No lo ejecutan: eso ocurre en GitHub Actions."""

import re
from pathlib import Path

import pytest

RUTA = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"


@pytest.fixture(scope="module")
def workflow() -> str:
    return RUTA.read_text(encoding="utf-8")


def test_no_usa_secretos_ni_claves(workflow: str) -> None:
    assert "secrets." not in workflow
    assert not re.search(r"ANTHROPIC|ADMIN_TOKEN|API_KEY", workflow, re.IGNORECASE)


def test_permisos_de_solo_lectura(workflow: str) -> None:
    assert re.search(r"^permissions:\s*\n\s+contents: read\s*$", workflow, re.MULTILINE)
    assert "write" not in re.sub(r"#.*", "", workflow)


def test_no_usa_pull_request_target(workflow: str) -> None:
    assert "pull_request_target" not in workflow  # ejecutaría código de un fork con permisos del repositorio


def test_se_lanza_en_los_pull_request_y_en_main(workflow: str) -> None:
    assert re.search(r"^\s+pull_request:", workflow, re.MULTILINE)
    assert re.search(r"push:\s*\n\s+branches: \[main\]", workflow)


def test_ejecuta_pytest_en_las_dos_versiones_de_python(workflow: str) -> None:
    assert "python -m pytest" in workflow
    assert '"3.13"' in workflow and '"3.14"' in workflow


def test_las_acciones_llevan_version_fija(workflow: str) -> None:
    usos = re.findall(r"uses:\s*(\S+)", workflow)
    assert usos and all(re.search(r"@v\d+", u) for u in usos), usos  # nunca @main ni @master


def test_construye_la_imagen_sin_publicarla(workflow: str) -> None:
    assert "docker build" in workflow
    assert not re.search(r"docker (push|login)|docker/login-action|docker/build-push-action", workflow)


def test_el_workflow_no_se_cuela_en_la_imagen() -> None:
    ignorados = (RUTA.parent.parent.parent / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert ".github" in ignorados
