import math
import re
import zlib
from pathlib import Path

import pytest

from app import rag

CARPETA = Path(__file__).parent.parent / "data" / "documentos"
DIM = 4096
# Umbral propio del embebedor falso; el de producción se calibra con el modelo real.
UMBRAL_FALSO = 0.9


def _palabras(texto: str) -> list[str]:
    return [p.rstrip("s") for p in re.findall(r"\w+", texto.lower()) if len(p) > 3]


def embebedor_falso(textos: list[str]) -> list[list[float]]:
    """Bolsa de palabras con hash determinista: sin modelo ni red."""
    vectores = []
    for texto in textos:
        v = [0.0] * DIM
        for palabra in _palabras(texto):
            v[zlib.crc32(palabra.encode()) % DIM] += 1.0
        norma = math.sqrt(sum(x * x for x in v)) or 1.0
        vectores.append([x / norma for x in v])
    return vectores


@pytest.fixture
def coleccion(tmp_path: Path):
    col = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(CARPETA, col, embebedor_falso)
    return col


def test_trocear_da_un_fragmento_por_seccion() -> None:
    texto = (CARPETA / "cambios.md").read_text(encoding="utf-8")
    fragmentos = rag.trocear(texto, "cambios.md")
    assert [f.seccion for f in fragmentos] == [
        "Plazo",
        "Qué pedidos se pueden cambiar",
        "Cómo se tramita",
        "Coste",
    ]
    assert all(f.archivo == "cambios.md" and f.texto for f in fragmentos)


def test_trocear_ignora_texto_sin_secciones() -> None:
    assert rag.trocear("# Solo título\nsin secciones", "x.md") == []


def test_indexar_cuenta_todos_los_fragmentos(coleccion) -> None:
    assert coleccion.count() == len(rag.cargar_fragmentos(CARPETA))


def test_indexar_dos_veces_no_duplica(coleccion) -> None:
    antes = coleccion.count()
    rag.indexar(CARPETA, coleccion, embebedor_falso)
    assert coleccion.count() == antes


def test_indexar_elimina_fragmentos_que_ya_no_existen(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("## Uno\ntexto uno\n\n## Dos\ntexto dos\n", encoding="utf-8")
    col = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(docs, col, embebedor_falso)
    (docs / "a.md").write_text("## Uno\ntexto uno\n", encoding="utf-8")
    rag.indexar(docs, col, embebedor_falso)
    assert col.get()["ids"] == ["a.md#Uno"]


def test_buscar_lavar_maillot_devuelve_lavado(coleccion) -> None:
    resultados = rag.buscar("¿Cómo lavo el maillot?", coleccion, embebedor_falso, umbral=UMBRAL_FALSO)
    assert resultados
    assert resultados[0].fragmento.id == "lavado.md#Maillots"


def test_buscar_plazo_de_cambio_devuelve_cambios(coleccion) -> None:
    resultados = rag.buscar("¿Cuál es el plazo para pedir un cambio?", coleccion, embebedor_falso, umbral=UMBRAL_FALSO)
    assert resultados[0].fragmento.archivo == "cambios.md"


def test_buscar_pregunta_sin_relacion_devuelve_vacio(coleccion) -> None:
    assert rag.buscar("¿Qué tiempo hará mañana en Madrid?", coleccion, embebedor_falso, umbral=UMBRAL_FALSO) == []


def test_buscar_en_coleccion_vacia_devuelve_vacio(tmp_path: Path) -> None:
    col = rag.abrir_coleccion(tmp_path / "chroma")
    assert rag.buscar("maillot", col, embebedor_falso) == []


def test_formatear_fuentes_sin_repetidos() -> None:
    f = rag.Fragmento("lavado.md", "Maillots", "t")
    g = rag.Fragmento("tallas.md", "Cómo medirte", "t")
    resultados = [rag.Resultado(f, 0.1), rag.Resultado(g, 0.2), rag.Resultado(f, 0.3)]
    assert rag.formatear_fuentes(resultados) == ["lavado.md#Maillots", "tallas.md#Cómo medirte"]


def test_embebedor_real_carga_el_modelo_una_sola_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys
    import types

    class ModeloFalso:
        creados = 0

        def __init__(self, nombre: str) -> None:
            ModeloFalso.creados += 1

        def embed(self, textos: list[str]):
            return [types.SimpleNamespace(tolist=lambda: [1.0, 0.0]) for _ in textos]

    monkeypatch.setitem(sys.modules, "fastembed", types.SimpleNamespace(TextEmbedding=ModeloFalso))
    rag._cargar_modelo.cache_clear()
    try:
        assert rag.embeber_con_fastembed(["a", "b"]) == [[1.0, 0.0], [1.0, 0.0]]
        rag.embeber_con_fastembed(["c"])
        assert ModeloFalso.creados == 1
    finally:
        rag._cargar_modelo.cache_clear()
