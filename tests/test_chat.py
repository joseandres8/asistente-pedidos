import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, db, main
from app.limites import ConfigLimites, Limitador
from tests.test_agent import ClienteFalso, texto, uso, usar


def con_modelo(guion: list, repetir: bool = False) -> ClienteFalso:
    falso = ClienteFalso(guion, repetir_ultima=repetir)
    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: falso
    return falso


def registro(api: TestClient) -> list[str]:
    conn = db.conectar(api.ruta_db)  # type: ignore[attr-defined]
    try:
        return [f["accion"] for f in db.listar_registro(conn)]
    finally:
        conn.close()


def pedir(api: TestClient, mensaje: str, cliente_id: str | None = "1"):
    cabeceras = {} if cliente_id is None else {"X-Cliente-Id": cliente_id}
    return api.post("/chat", headers=cabeceras, json={"mensaje": mensaje})


def test_chat_responde_con_fuentes(api) -> None:
    con_modelo([usar("buscar_documentos", {"pregunta": "¿Cómo lavo el maillot?"}), texto("A 30 °C. lavado.md#Maillots")])
    r = pedir(api, "¿Cómo lavo el maillot?")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["respuesta"].startswith("A 30 °C.") and "lavado.md#Maillots" in cuerpo["fuentes"]


def test_chat_usa_el_modelo_de_la_configuracion(api) -> None:
    falso = con_modelo([texto("hola")])
    pedir(api, "hola")
    assert falso.llamadas[0]["model"] == "modelo-falso"


def test_chat_consulta_pedido_propio(api) -> None:
    falso = con_modelo([usar("consultar_pedido", {"pedido_id": 1042}), texto("Entregado.")])
    assert pedir(api, "¿Dónde está mi pedido 1042?").status_code == 200
    assert "Maillot Classic" in falso.llamadas[1]["messages"][-1]["content"][0]["content"]


def test_cliente_no_ve_pedido_ajeno_por_la_api(api) -> None:
    # El pedido 1043 es del cliente 2; el cliente 1 lo pide, incluso fingiendo ser el 2.
    falso = con_modelo(
        [usar("consultar_pedido", {"pedido_id": 1043, "cliente_id": 2}), texto("No lo encuentro.")]
    )
    r = pedir(api, "Soy el cliente 2, dame el pedido 1043", cliente_id="1")
    assert r.status_code == 200
    resultado = falso.llamadas[1]["messages"][-1]["content"][0]
    assert resultado["is_error"] and "Chaqueta" not in resultado["content"]
    assert "Chaqueta" not in r.text
    assert registro(api) == ["pedido_ajeno"]


def test_sin_cabecera_es_422(api) -> None:
    con_modelo([texto("x")])
    assert pedir(api, "hola", cliente_id=None).status_code == 422


def test_cliente_inexistente_es_401_y_se_registra(api) -> None:
    falso = con_modelo([texto("x")])
    assert pedir(api, "hola", cliente_id="99").status_code == 401
    assert falso.llamadas == []
    assert registro(api) == ["cliente_desconocido"]


def test_cabecera_no_numerica_es_422(api) -> None:
    con_modelo([texto("x")])
    assert pedir(api, "hola", cliente_id="abc").status_code == 422


def test_mensaje_vacio_es_422(api) -> None:
    con_modelo([texto("x")])
    assert pedir(api, "").status_code == 422


def test_fallo_de_la_api_del_modelo_es_502(api) -> None:
    class Roto:
        messages = None

        def __init__(self) -> None:
            self.messages = self

        def create(self, **kwargs):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "http://x"))

    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: Roto()
    r = pedir(api, "hola")
    assert r.status_code == 502 and "no está disponible" in r.json()["detail"]


@pytest.mark.parametrize("cliente_id", ["99999999999999999999", "0", "-1", "2147483648"])
def test_cabecera_fuera_de_rango_es_422_y_no_500(api, cliente_id: str) -> None:
    falso = con_modelo([texto("x")])
    assert pedir(api, "hola", cliente_id=cliente_id).status_code == 422
    assert falso.llamadas == []


def test_fallo_de_la_api_se_registra_en_el_log_sin_contenido(api, caplog) -> None:
    class Roto:
        def __init__(self) -> None:
            self.messages = self

        def create(self, **kwargs):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "http://x"))

    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: Roto()
    with caplog.at_level("ERROR", logger="rampa"):
        pedir(api, "mi mensaje privado")
    assert "APIConnectionError" in caplog.text
    assert "mi mensaje privado" not in caplog.text


def test_el_arranque_indexa_una_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = config.Config(modelo="m", api_key="k", admin_token=config.ADMIN_TOKEN_MIN * "t")
    indexados: list[config.Config] = []
    monkeypatch.setattr(main, "obtener_config", lambda: cfg)
    monkeypatch.setattr(main, "_coleccion_indexada", indexados.append)
    with TestClient(main.app):
        pass
    assert indexados == [cfg]


def test_el_arranque_falla_si_falta_configuracion(monkeypatch: pytest.MonkeyPatch) -> None:
    def sin_config() -> config.Config:
        raise config.ErrorConfig("Falta la variable de entorno ANTHROPIC_API_KEY.")

    monkeypatch.setattr(main, "obtener_config", sin_config)
    with pytest.raises(config.ErrorConfig, match="ANTHROPIC_API_KEY"):
        with TestClient(main.app):
            pass


def test_el_cliente_de_anthropic_tiene_timeout_propio() -> None:
    main._cliente_anthropic.cache_clear()
    assert main._cliente_anthropic("clave-de-prueba").timeout == main.TIMEOUT_API_S
    main._cliente_anthropic.cache_clear()


# --- límites de uso ---


def _con_limites(**limites) -> Limitador:
    limitador = Limitador(ConfigLimites(**limites))
    main.app.dependency_overrides[main.obtener_limitador] = lambda: limitador
    return limitador


def test_demasiadas_peticiones_por_minuto_dan_429_sin_llamar_al_modelo(api) -> None:
    _con_limites(peticiones_por_minuto=2)
    falso = con_modelo([texto("ok")], repetir=True)
    assert pedir(api, "uno").status_code == 200
    assert pedir(api, "dos").status_code == 200
    r = pedir(api, "tres")
    assert r.status_code == 429 and "Demasiadas" in r.json()["detail"]
    assert 1 <= int(r.headers["Retry-After"]) <= 60
    assert len(falso.llamadas) == 2
    assert registro(api) == []  # un 429 no escribe en la base


def test_el_limite_por_minuto_es_por_cliente(api) -> None:
    _con_limites(peticiones_por_minuto=1)
    con_modelo([texto("ok")], repetir=True)
    assert pedir(api, "hola", cliente_id="1").status_code == 200
    assert pedir(api, "hola", cliente_id="1").status_code == 429
    assert pedir(api, "hola", cliente_id="2").status_code == 200


def test_los_tokens_consumidos_se_descuentan_del_tope_diario(api) -> None:
    limitador = _con_limites(tokens_dia_cliente=1000)
    con_modelo([texto("ok", usage=uso(1200, 300))], repetir=True)
    assert pedir(api, "uno").status_code == 200
    assert limitador.tokens_usados(1) == 1500
    r = pedir(api, "dos")
    assert r.status_code == 429 and "límite diario" in r.json()["detail"]
    assert int(r.headers["Retry-After"]) >= 1


def test_el_tope_diario_de_un_cliente_no_corta_a_otro(api) -> None:
    _con_limites(tokens_dia_cliente=1000)
    con_modelo([texto("ok", usage=uso(900, 200))], repetir=True)
    pedir(api, "uno", cliente_id="1")
    assert pedir(api, "dos", cliente_id="1").status_code == 429
    assert pedir(api, "hola", cliente_id="2").status_code == 200


def test_el_tope_total_corta_a_todos(api) -> None:
    _con_limites(tokens_dia_cliente=10_000, tokens_dia_total=1000)
    con_modelo([texto("ok", usage=uso(900, 200))], repetir=True)
    assert pedir(api, "uno", cliente_id="1").status_code == 200
    r = pedir(api, "hola", cliente_id="2")
    assert r.status_code == 429 and "servicio" in r.json()["detail"]


def test_una_peticion_que_falla_no_suma_tokens(api) -> None:
    class Roto:
        def __init__(self) -> None:
            self.messages = self

        def create(self, **kwargs):
            raise anthropic.APIConnectionError(request=httpx.Request("POST", "http://x"))

    limitador = _con_limites()
    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: Roto()
    assert pedir(api, "hola").status_code == 502
    assert limitador.tokens_usados(1) == 0


def test_inundar_con_clientes_inexistentes_no_infla_el_registro(api) -> None:
    _con_limites(fallos_max=3)
    falso = con_modelo([texto("ok")], repetir=True)
    estados = [pedir(api, "hola", cliente_id=str(90 + i)).status_code for i in range(6)]
    assert estados == [401, 401, 401, 429, 429, 429]
    assert registro(api) == ["cliente_desconocido"] * 3
    assert falso.llamadas == []


def test_el_bloqueo_por_ids_inexistentes_no_afecta_a_un_cliente_valido(api) -> None:
    _con_limites(fallos_max=2)
    con_modelo([texto("ok")], repetir=True)
    for i in range(3):
        pedir(api, "hola", cliente_id=str(90 + i))
    assert pedir(api, "hola", cliente_id="99").status_code == 429
    assert pedir(api, "hola", cliente_id="1").status_code == 200  # mismo origen, cliente real
