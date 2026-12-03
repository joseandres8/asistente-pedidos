from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config, datos_demo, main, rag
from app.limites import Limitador
from tests.test_rag import CARPETA, UMBRAL_FALSO, embebedor_falso

TOKEN_ADMIN = "token-de-administracion-de-prueba"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[TestClient]:
    ruta_db = tmp_path / "rampa.db"
    datos_demo.crear_base_demo(ruta_db, date.today())
    cfg = config.Config(modelo="modelo-falso", api_key="sin-clave", admin_token=TOKEN_ADMIN, ruta_db=ruta_db)
    coleccion = rag.abrir_coleccion(tmp_path / "chroma")
    rag.indexar(CARPETA, coleccion, embebedor_falso)
    main.app.dependency_overrides.update(
        {
            main.obtener_config: lambda: cfg,
            main.obtener_coleccion: lambda: coleccion,
            main.obtener_embebedor: lambda: embebedor_falso,
            main.obtener_umbral: lambda: UMBRAL_FALSO,
            main.obtener_limitador: lambda: limitador,  # uno nuevo por test: el real se cachea por proceso
        }
    )
    limitador = Limitador(cfg.limites)
    cliente = TestClient(main.app)
    cliente.limitador = limitador  # type: ignore[attr-defined]
    cliente.ruta_db = ruta_db  # type: ignore[attr-defined]
    yield cliente
    main.app.dependency_overrides.clear()
