import pytest

from app import config


def test_lee_modelo_y_clave() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "modelo-x", "ANTHROPIC_API_KEY": "clave", "ADMIN_TOKEN": "tok"})
    assert (cfg.modelo, cfg.api_key, cfg.admin_token) == ("modelo-x", "clave", "tok")


@pytest.mark.parametrize("falta", ["ANTHROPIC_MODEL", "ANTHROPIC_API_KEY", "ADMIN_TOKEN"])
def test_falta_una_variable(falta: str) -> None:
    entorno = {"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": "t"}
    del entorno[falta]
    with pytest.raises(config.ErrorConfig, match=falta):
        config.cargar_config(entorno)


def test_variable_vacia_cuenta_como_ausente() -> None:
    with pytest.raises(config.ErrorConfig):
        config.cargar_config({"ANTHROPIC_MODEL": "  ", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": "t"})


def test_las_rutas_no_dependen_del_directorio_actual() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": "t"})
    assert cfg.ruta_db.is_absolute() and cfg.carpeta_documentos.is_dir()


def test_repr_no_muestra_secretos() -> None:
    cfg = config.Config(modelo="m", api_key="sk-ant-clave-secreta", admin_token="token-secreto-de-prueba-0123456789")
    texto = repr(cfg) + str(cfg)
    assert "clave-secreta" not in texto and "token-secreto" not in texto
    assert "modelo" in texto  # el resto sigue siendo visible para depurar
