import pytest

from app import config

TOKEN = "x" * config.ADMIN_TOKEN_MIN


def test_lee_modelo_y_clave() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "modelo-x", "ANTHROPIC_API_KEY": "clave", "ADMIN_TOKEN": TOKEN})
    assert (cfg.modelo, cfg.api_key, cfg.admin_token) == ("modelo-x", "clave", TOKEN)


@pytest.mark.parametrize("falta", ["ANTHROPIC_MODEL", "ANTHROPIC_API_KEY", "ADMIN_TOKEN"])
def test_falta_una_variable(falta: str) -> None:
    entorno = {"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": TOKEN}
    del entorno[falta]
    with pytest.raises(config.ErrorConfig, match=falta):
        config.cargar_config(entorno)


def test_variable_vacia_cuenta_como_ausente() -> None:
    with pytest.raises(config.ErrorConfig):
        config.cargar_config({"ANTHROPIC_MODEL": "  ", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": TOKEN})


def test_las_rutas_no_dependen_del_directorio_actual() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": TOKEN})
    assert cfg.ruta_db.is_absolute() and cfg.carpeta_documentos.is_dir()


def test_repr_no_muestra_secretos() -> None:
    cfg = config.Config(modelo="m", api_key="sk-ant-clave-secreta", admin_token="token-secreto-de-prueba-0123456789")
    texto = repr(cfg) + str(cfg)
    assert "clave-secreta" not in texto and "token-secreto" not in texto
    assert "modelo" in texto  # el resto sigue siendo visible para depurar


@pytest.mark.parametrize("token", ["a", "x" * (config.ADMIN_TOKEN_MIN - 1)])
def test_admin_token_demasiado_corto(token: str) -> None:
    with pytest.raises(config.ErrorConfig, match="al menos 32"):
        config.cargar_config({"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": token})


def test_admin_token_de_longitud_minima_se_acepta() -> None:
    cfg = config.cargar_config({"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": TOKEN})
    assert cfg.admin_token == TOKEN


def _entorno(**extra: str) -> dict[str, str]:
    return {"ANTHROPIC_MODEL": "m", "ANTHROPIC_API_KEY": "k", "ADMIN_TOKEN": TOKEN, **extra}


def test_los_limites_tienen_valores_por_defecto() -> None:
    limites = config.cargar_config(_entorno()).limites
    assert (limites.peticiones_por_minuto, limites.tokens_dia_cliente, limites.tokens_dia_total, limites.fallos_max) == (10, 50_000, 200_000, 5)


def test_los_limites_se_configuran_por_entorno() -> None:
    cfg = config.cargar_config(_entorno(
        LIMITE_PETICIONES_MIN="3", LIMITE_TOKENS_DIA_CLIENTE="1000", LIMITE_TOKENS_DIA_TOTAL="5000", LIMITE_FALLOS_MAX="2"
    ))
    assert (cfg.limites.peticiones_por_minuto, cfg.limites.tokens_dia_cliente, cfg.limites.tokens_dia_total, cfg.limites.fallos_max) == (3, 1000, 5000, 2)


@pytest.mark.parametrize("valor", ["abc", "0", "-1", "1.5", "10 mil"])
def test_un_limite_invalido_impide_arrancar(valor: str) -> None:
    with pytest.raises(config.ErrorConfig, match="LIMITE_PETICIONES_MIN"):
        config.cargar_config(_entorno(LIMITE_PETICIONES_MIN=valor))


def test_un_limite_vacio_usa_el_valor_por_defecto() -> None:
    assert config.cargar_config(_entorno(LIMITE_PETICIONES_MIN="  ")).limites.peticiones_por_minuto == 10


def test_el_repr_de_config_con_limites_sigue_sin_secretos() -> None:
    assert "x" * 32 not in repr(config.cargar_config(_entorno()))
