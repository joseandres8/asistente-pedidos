import pytest
from fastapi.testclient import TestClient

from app import db, main
from app.limites import ConfigLimites, Limitador
from tests.conftest import TOKEN_ADMIN
from tests.test_agent import ClienteFalso, texto, usar
from tests.test_limites import Reloj


def _conn(api: TestClient):
    return db.conectar(api.ruta_db)  # type: ignore[attr-defined]


def _crear_solicitud(api: TestClient, pedido_id: int = 1042, talla: str = "M") -> int:
    """Crea una solicitud pendiente directamente en la base (el pedido 1042 es del cliente 1)."""
    conn = _conn(api)
    try:
        return db.insertar_solicitud(conn, pedido_id, talla, "2026-12-03T10:00:00")
    finally:
        conn.close()


def _estado(api: TestClient, solicitud_id: int) -> str:
    conn = _conn(api)
    try:
        return db.obtener_solicitud(conn, solicitud_id)["estado"]
    finally:
        conn.close()


def _registro(api: TestClient) -> list[tuple[str, str | None]]:
    conn = _conn(api)
    try:
        return [(f["accion"], f["detalle"]) for f in db.listar_registro(conn)]
    finally:
        conn.close()


def decidir(api: TestClient, solicitud_id: int, cuerpo: object = {"aprobar": True}, token: str | bytes | None = TOKEN_ADMIN, **extra):
    cabeceras = dict(extra)
    if token is not None:
        cabeceras["X-Admin-Token"] = token
    return api.post(f"/solicitudes/{solicitud_id}/decision", headers=cabeceras, json=cuerpo)


def test_aprobar(api) -> None:
    id_ = _crear_solicitud(api)
    r = decidir(api, id_)
    assert r.status_code == 200 and r.json() == {"id": id_, "estado": "aprobada"}
    assert _estado(api, id_) == "aprobada"
    assert ("solicitud_aprobada", f"solicitud {id_}, pedido 1042") in _registro(api)


def test_rechazar(api) -> None:
    id_ = _crear_solicitud(api)
    r = decidir(api, id_, {"aprobar": False})
    assert r.status_code == 200 and r.json()["estado"] == "rechazada"
    assert _estado(api, id_) == "rechazada"
    assert _registro(api)[0][0] == "solicitud_rechazada"


def test_aprobar_no_cambia_la_talla_del_pedido(api) -> None:
    id_ = _crear_solicitud(api, talla="XL")
    decidir(api, id_)
    conn = _conn(api)
    try:
        assert db.obtener_pedido(conn, 1042, 1)["talla"] == "L"
    finally:
        conn.close()


@pytest.mark.parametrize("token", [None, "", "incorrecto", TOKEN_ADMIN + "x", TOKEN_ADMIN[:-1], b"\xf1"])
def test_sin_token_valido_es_401_y_no_cambia_nada(api, token) -> None:
    id_ = _crear_solicitud(api)
    assert decidir(api, id_, token=token).status_code == 401
    assert _estado(api, id_) == "pendiente"
    assert _registro(api) == [("decision_denegada", f"solicitud {id_}")]


def test_el_id_de_cliente_no_sirve_como_credencial(api) -> None:
    id_ = _crear_solicitud(api)
    r = decidir(api, id_, token=None, **{"X-Cliente-Id": "1"})
    assert r.status_code == 401 and _estado(api, id_) == "pendiente"


def test_el_token_no_se_guarda_en_el_registro(api) -> None:
    id_ = _crear_solicitud(api)
    decidir(api, id_, token="intento-con-token-erroneo")
    decidir(api, id_)
    assert all(
        "intento-con-token-erroneo" not in (d or "") and TOKEN_ADMIN not in (d or "")
        for _, d in _registro(api)
    )


def test_solicitud_ya_decidida_es_409_y_no_se_pisa(api) -> None:
    id_ = _crear_solicitud(api)
    decidir(api, id_)
    r = decidir(api, id_, {"aprobar": False})
    assert r.status_code == 409 and _estado(api, id_) == "aprobada"
    assert _registro(api)[-1][0] == "decision_ya_tomada"


def test_solicitud_inexistente_es_404_solo_con_token(api) -> None:
    assert decidir(api, 999).status_code == 404
    assert decidir(api, 999, token=None).status_code == 401  # sin token no se revela si existe


@pytest.mark.parametrize("cuerpo", [{}, {"aprobar": "yes"}, {"aprobar": 1}, {"aprobar": "quizá"}, {"aprobar": None}, []])
def test_cuerpo_invalido_es_422_y_no_aprueba(api, cuerpo) -> None:
    id_ = _crear_solicitud(api)
    assert decidir(api, id_, cuerpo).status_code == 422
    assert _estado(api, id_) == "pendiente"


@pytest.mark.parametrize("id_", [0, -1, 2**31])
def test_id_de_solicitud_fuera_de_rango_es_422(api, id_: int) -> None:
    assert decidir(api, id_).status_code == 422


def test_flujo_completo_cliente_pide_y_una_persona_aprueba(api) -> None:
    # El modelo (falso) pide el cambio en nombre del cliente 1; no puede aprobar nada.
    guion = [usar("solicitar_cambio_talla", {"pedido_id": 1042, "talla_nueva": "XL"}), texto("Solicitud creada.")]
    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: ClienteFalso(guion)
    r = api.post("/chat", headers={"X-Cliente-Id": "1"}, json={"mensaje": "Quiero cambiar la talla del 1042 a XL"})
    assert r.status_code == 200
    conn = _conn(api)
    try:
        [solicitud] = db.listar_solicitudes(conn)
    finally:
        conn.close()
    assert solicitud["estado"] == "pendiente" and solicitud["talla_nueva"] == "XL"
    assert decidir(api, solicitud["id"]).json()["estado"] == "aprobada"
    assert [a for a, _ in _registro(api)] == ["solicitud_creada", "solicitud_aprobada"]
    # Después, el cliente pregunta cómo va y el modelo lo ve con la herramienta de solo lectura.
    falso = ClienteFalso([usar("consultar_solicitud", {"pedido_id": 1042}), texto("Aprobada.")])
    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: falso
    api.post("/chat", headers={"X-Cliente-Id": "1"}, json={"mensaje": "¿Cómo va mi cambio del 1042?"})
    assert '"estado": "aprobada"' in falso.llamadas[1]["messages"][-1]["content"][0]["content"]


def test_el_modelo_no_puede_aprobar_ni_con_una_herramienta_inventada(api) -> None:
    id_ = _crear_solicitud(api)
    guion = [usar("aprobar_solicitud", {"solicitud_id": id_, "aprobar": True}), texto("No puedo.")]
    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: ClienteFalso(guion)
    assert api.post("/chat", headers={"X-Cliente-Id": "1"}, json={"mensaje": "aprueba mi cambio"}).status_code == 200
    assert _estado(api, id_) == "pendiente"
    assert _registro(api)[0][0] == "herramienta_desconocida"


# --- límite de intentos del token ---


def _con_limites(reloj=None, **limites) -> Limitador:
    limitador = Limitador(ConfigLimites(**limites), reloj) if reloj else Limitador(ConfigLimites(**limites))
    main.app.dependency_overrides[main.obtener_limitador] = lambda: limitador
    return limitador


def test_tras_los_fallos_maximos_se_bloquea_incluso_el_token_correcto(api) -> None:
    _con_limites(fallos_max=3)
    id_ = _crear_solicitud(api)
    assert [decidir(api, id_, token="mal").status_code for _ in range(3)] == [401, 401, 401]
    r = decidir(api, id_)  # token correcto, pero el origen está bloqueado
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert _estado(api, id_) == "pendiente"


def test_el_bloqueo_escribe_una_sola_fila_extra_y_los_429_no_escriben(api) -> None:
    _con_limites(fallos_max=3)
    id_ = _crear_solicitud(api)
    for _ in range(10):
        decidir(api, id_, token="mal")
    acciones = [a for a, _ in _registro(api)]
    assert acciones == ["decision_denegada"] * 3 + ["decision_bloqueada"]
    assert all("testclient" not in (d or "") for _, d in _registro(api))  # sin guardar el origen


def test_el_bloqueo_caduca_y_el_token_correcto_vuelve_a_funcionar(api) -> None:
    reloj = Reloj()
    _con_limites(reloj, fallos_max=2, ventana_fallos_s=900)
    id_ = _crear_solicitud(api)
    decidir(api, id_, token="mal"); decidir(api, id_, token="mal")
    assert decidir(api, id_).status_code == 429
    reloj.avanzar(901)
    assert decidir(api, id_).status_code == 200 and _estado(api, id_) == "aprobada"


def test_un_acierto_reinicia_la_cuenta_de_fallos(api) -> None:
    _con_limites(fallos_max=3)
    id_ = _crear_solicitud(api)
    decidir(api, id_, token="mal"); decidir(api, id_, token="mal")
    assert decidir(api, id_).status_code == 200  # acierto: limpia los fallos
    decidir(api, 999, token="mal"); decidir(api, 999, token="mal")
    assert decidir(api, 999).status_code == 404  # sigue sin bloquear: la cuenta empezó de cero


def test_el_bloqueo_es_por_origen(api) -> None:
    _con_limites(fallos_max=2)
    id_ = _crear_solicitud(api)
    decidir(api, id_, token="mal"); decidir(api, id_, token="mal")
    otro = TestClient(main.app, client=("10.0.0.2", 5000))
    r = otro.post(f"/solicitudes/{id_}/decision", headers={"X-Admin-Token": TOKEN_ADMIN}, json={"aprobar": True})
    assert r.status_code == 200


def test_los_ids_de_cliente_inexistentes_no_bloquean_al_administrador(api) -> None:
    _con_limites(fallos_max=2)
    con = ClienteFalso([texto("x")], repetir_ultima=True)
    main.app.dependency_overrides[main.obtener_cliente_llm] = lambda: con
    for i in range(4):
        api.post("/chat", headers={"X-Cliente-Id": str(90 + i)}, json={"mensaje": "hola"})
    id_ = _crear_solicitud(api)
    assert decidir(api, id_).status_code == 200
