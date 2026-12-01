from pathlib import Path

import pytest

CARPETA = Path(__file__).parent.parent / "data" / "documentos"


@pytest.mark.parametrize("nombre", ["lavado.md", "tallas.md", "cambios.md"])
def test_documento_existe_y_tiene_secciones(nombre: str) -> None:
    texto = (CARPETA / nombre).read_text(encoding="utf-8")
    assert texto.count("\n## ") >= 2


def test_politica_de_cambios_recoge_plazo_de_30_dias() -> None:
    texto = (CARPETA / "cambios.md").read_text(encoding="utf-8")
    assert "30 días" in texto
