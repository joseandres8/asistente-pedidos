"""RAG: trocear documentos, indexarlos en ChromaDB y buscar con cita.

El embebedor se inyecta: los tests usan uno falso y no descargan ningún modelo.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import chromadb
from chromadb.api.models.Collection import Collection

Embebedor = Callable[[list[str]], list[list[float]]]

# Modelo multilingüe pequeño de fastembed (probado con descarga real, dim 384).
MODELO_EMBEDDINGS = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Calibrado con 8 preguntas (5 con respuesta, 3 sin relación) sobre data/documentos:
# el mejor acierto más lejano está a 0.735 y la pregunta sin relación más cercana a 0.796.
# 0.76 queda en medio de ese hueco; el margen es pequeño, revisar con las 20 preguntas de evaluación.
UMBRAL_DISTANCIA = 0.76

NOMBRE_COLECCION = "documentos"


@dataclass(frozen=True)
class Fragmento:
    archivo: str
    seccion: str
    texto: str

    @property
    def id(self) -> str:
        return f"{self.archivo}#{self.seccion}"

    @property
    def texto_indexable(self) -> str:
        """Lo que se convierte en vector: el título ayuda a encontrar la sección."""
        return f"{self.seccion}. {self.texto}"


@dataclass(frozen=True)
class Resultado:
    fragmento: Fragmento
    distancia: float


def trocear(texto: str, archivo: str) -> list[Fragmento]:
    """Divide un documento en fragmentos, uno por cada sección `##`."""
    fragmentos: list[Fragmento] = []
    for bloque in re.split(r"^## ", texto, flags=re.MULTILINE)[1:]:
        titulo, _, cuerpo = bloque.partition("\n")
        cuerpo = cuerpo.strip()
        if cuerpo:
            fragmentos.append(Fragmento(archivo, titulo.strip(), cuerpo))
    return fragmentos


def cargar_fragmentos(carpeta: Path) -> list[Fragmento]:
    fragmentos: list[Fragmento] = []
    for ruta in sorted(carpeta.glob("*.md")):
        fragmentos += trocear(ruta.read_text(encoding="utf-8"), ruta.name)
    return fragmentos


@cache
def _cargar_modelo():  # type: ignore[no-untyped-def]
    """Carga el modelo una sola vez por proceso. Importa fastembed aquí para no cargarlo en los tests."""
    from fastembed import TextEmbedding

    return TextEmbedding(MODELO_EMBEDDINGS)


def embeber_con_fastembed(textos: list[str]) -> list[list[float]]:
    """Embebedor real."""
    return [vector.tolist() for vector in _cargar_modelo().embed(textos)]


def abrir_coleccion(ruta: Path) -> Collection:
    cliente = chromadb.PersistentClient(path=str(ruta))
    return cliente.get_or_create_collection(
        NOMBRE_COLECCION, metadata={"hnsw:space": "cosine"}
    )


def indexar(carpeta: Path, coleccion: Collection, embebedor: Embebedor) -> int:
    """Indexa los documentos. Es idempotente: reindexar no duplica ni deja restos."""
    fragmentos = cargar_fragmentos(carpeta)
    ids = [f.id for f in fragmentos]
    obsoletos = [i for i in coleccion.get()["ids"] if i not in ids]
    if obsoletos:
        coleccion.delete(ids=obsoletos)
    if fragmentos:
        coleccion.upsert(
            ids=ids,
            embeddings=embebedor([f.texto_indexable for f in fragmentos]),
            documents=[f.texto for f in fragmentos],
            metadatas=[{"archivo": f.archivo, "seccion": f.seccion} for f in fragmentos],
        )
    return len(fragmentos)


def buscar(
    pregunta: str,
    coleccion: Collection,
    embebedor: Embebedor,
    k: int = 3,
    umbral: float = UMBRAL_DISTANCIA,
) -> list[Resultado]:
    """Devuelve hasta k fragmentos. Lista vacía si ninguno es lo bastante cercano."""
    if coleccion.count() == 0:
        return []
    respuesta = coleccion.query(
        query_embeddings=embebedor([pregunta]),
        n_results=min(k, coleccion.count()),
    )
    resultados: list[Resultado] = []
    for texto, meta, distancia in zip(
        respuesta["documents"][0], respuesta["metadatas"][0], respuesta["distances"][0]
    ):
        if distancia <= umbral:
            fragmento = Fragmento(str(meta["archivo"]), str(meta["seccion"]), texto)
            resultados.append(Resultado(fragmento, distancia))
    return resultados


def formatear_fuentes(resultados: list[Resultado]) -> list[str]:
    """Citas sin repetir, en orden: `lavado.md#Maillots`."""
    return list(dict.fromkeys(r.fragmento.id for r in resultados))
