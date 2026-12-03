import pytest

from app import config


def test_lee_modelo_y_clave() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "modelo-x", "ANTHROPIC_API_KEY": "clave"})
    assert (cfg.modelo, cfg.api_key) == ("modelo-x", "clave")


@pytest.mark.parametrize("falta", ["ANTHROPIC_MODEL", "ANTHROPIC_API_KEY"])
def test_falta_una_variable(falta: str) -> None:
    entorno = {"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k"}
    del entorno[falta]
    with pytest.raises(config.ErrorConfig, match=falta):
        config.cargar_config(entorno)


def test_variable_vacia_cuenta_como_ausente() -> None:
    with pytest.raises(config.ErrorConfig):
        config.cargar_config({"ANTHROPIC_MODEL": "  ", "ANTHROPIC_API_KEY": "k"})


def test_las_rutas_no_dependen_del_directorio_actual() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k"})
    assert cfg.ruta_db.is_absolute() and cfg.carpeta_documentos.is_dir()
