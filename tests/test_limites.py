import threading

import pytest

from app.limites import SEGUNDOS_DIA, ConfigLimites, LimiteSuperado, Limitador


class Reloj:
    def __init__(self, t: float = 1_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def avanzar(self, segundos: float) -> None:
        self.t += segundos


@pytest.fixture
def reloj() -> Reloj:
    return Reloj(10 * SEGUNDOS_DIA + 100)  # justo después de una medianoche UTC


def _limitador(reloj: Reloj, **cfg) -> Limitador:
    return Limitador(ConfigLimites(**cfg), reloj)


# --- peticiones por minuto ---


def test_permite_hasta_el_maximo_y_corta_la_siguiente(reloj) -> None:
    lim = _limitador(reloj, peticiones_por_minuto=3)
    for _ in range(3):
        lim.comprobar_peticion(1)
    with pytest.raises(LimiteSuperado, match="Demasiadas") as error:
        lim.comprobar_peticion(1)
    assert 1 <= error.value.reintentar_en <= 60


def test_la_ventana_se_libera_con_el_tiempo(reloj) -> None:
    lim = _limitador(reloj, peticiones_por_minuto=2)
    lim.comprobar_peticion(1); lim.comprobar_peticion(1)
    reloj.avanzar(61)
    lim.comprobar_peticion(1)  # no lanza


def test_el_limite_es_por_cliente(reloj) -> None:
    lim = _limitador(reloj, peticiones_por_minuto=1)
    lim.comprobar_peticion(1)
    lim.comprobar_peticion(2)  # otro cliente: no lanza
    with pytest.raises(LimiteSuperado):
        lim.comprobar_peticion(1)


def test_una_peticion_rechazada_no_consume_cupo(reloj) -> None:
    lim = _limitador(reloj, peticiones_por_minuto=1)
    lim.comprobar_peticion(1)
    for _ in range(5):
        with pytest.raises(LimiteSuperado):
            lim.comprobar_peticion(1)
    reloj.avanzar(61)
    lim.comprobar_peticion(1)  # solo cuenta la que se aceptó


def test_con_hilos_no_se_cuela_ninguna_de_mas(reloj) -> None:
    lim = _limitador(reloj, peticiones_por_minuto=10)
    aceptadas: list[int] = []
    salida = threading.Barrier(8)

    def intentar() -> None:
        salida.wait()
        for _ in range(20):
            try:
                lim.comprobar_peticion(1)
                aceptadas.append(1)
            except LimiteSuperado:
                pass

    hilos = [threading.Thread(target=intentar) for _ in range(8)]
    [h.start() for h in hilos]; [h.join() for h in hilos]
    assert len(aceptadas) == 10


# --- tokens por día ---


def test_corta_al_alcanzar_el_tope_diario_del_cliente(reloj) -> None:
    lim = _limitador(reloj, tokens_dia_cliente=1000)
    lim.comprobar_peticion(1)
    lim.registrar_tokens(1, 1000)
    with pytest.raises(LimiteSuperado, match="límite diario de uso") as error:
        lim.comprobar_peticion(1)
    assert 1 <= error.value.reintentar_en <= SEGUNDOS_DIA


def test_el_tope_diario_es_por_cliente_y_el_otro_sigue_funcionando(reloj) -> None:
    lim = _limitador(reloj, tokens_dia_cliente=1000)
    lim.registrar_tokens(1, 5000)
    lim.comprobar_peticion(2)
    assert lim.tokens_usados(1) == 5000 and lim.tokens_usados(2) == 0


def test_corta_a_todos_al_alcanzar_el_tope_total(reloj) -> None:
    lim = _limitador(reloj, tokens_dia_cliente=10_000, tokens_dia_total=1500)
    lim.registrar_tokens(1, 800)
    lim.registrar_tokens(2, 800)
    with pytest.raises(LimiteSuperado, match="servicio"):
        lim.comprobar_peticion(3)


def test_los_contadores_se_reinician_al_cambiar_de_dia(reloj) -> None:
    lim = _limitador(reloj, tokens_dia_cliente=1000, tokens_dia_total=1000)
    lim.registrar_tokens(1, 2000)
    with pytest.raises(LimiteSuperado):
        lim.comprobar_peticion(1)
    reloj.avanzar(SEGUNDOS_DIA)
    lim.comprobar_peticion(1)
    assert lim.tokens_usados(1) == 0


@pytest.mark.parametrize("tokens", [0, -5])
def test_tokens_no_positivos_se_ignoran(reloj, tokens: int) -> None:
    lim = _limitador(reloj)
    lim.registrar_tokens(1, tokens)
    assert lim.tokens_usados(1) == 0


def test_una_peticion_puede_pasarse_del_tope_pero_la_siguiente_se_corta(reloj) -> None:
    lim = _limitador(reloj, tokens_dia_cliente=1000)
    lim.comprobar_peticion(1)
    lim.registrar_tokens(1, 4000)  # lo que costó esa petición, ya consumido
    with pytest.raises(LimiteSuperado):
        lim.comprobar_peticion(1)


# --- intentos fallidos del token de administración ---


def test_bloquea_tras_los_fallos_maximos_y_avisa_una_sola_vez(reloj) -> None:
    lim = _limitador(reloj, fallos_token_max=3)
    resultados = [lim.registrar_fallo_de_token("1.2.3.4") for _ in range(5)]
    assert resultados == [False, False, True, False, False]
    assert 1 <= lim.segundos_bloqueado("1.2.3.4") <= 900


def test_no_hay_bloqueo_por_debajo_del_maximo(reloj) -> None:
    lim = _limitador(reloj, fallos_token_max=3)
    lim.registrar_fallo_de_token("a"); lim.registrar_fallo_de_token("a")
    assert lim.segundos_bloqueado("a") == 0


def test_el_bloqueo_caduca(reloj) -> None:
    lim = _limitador(reloj, fallos_token_max=2, ventana_fallos_s=900)
    lim.registrar_fallo_de_token("a"); lim.registrar_fallo_de_token("a")
    assert lim.segundos_bloqueado("a") > 0
    reloj.avanzar(901)
    assert lim.segundos_bloqueado("a") == 0


def test_los_origenes_son_independientes(reloj) -> None:
    lim = _limitador(reloj, fallos_token_max=1)
    lim.registrar_fallo_de_token("a")
    assert lim.segundos_bloqueado("a") > 0 and lim.segundos_bloqueado("b") == 0


def test_un_acierto_limpia_los_fallos(reloj) -> None:
    lim = _limitador(reloj, fallos_token_max=3)
    lim.registrar_fallo_de_token("a"); lim.registrar_fallo_de_token("a")
    lim.limpiar_fallos_de_token("a")
    assert lim.registrar_fallo_de_token("a") is False and lim.segundos_bloqueado("a") == 0


def test_la_memoria_de_origenes_se_purga(reloj, monkeypatch) -> None:
    from app import limites
    monkeypatch.setattr(limites, "MAX_ORIGENES", 5)
    lim = _limitador(reloj, ventana_fallos_s=10)
    for i in range(10):
        lim.registrar_fallo_de_token(f"ip-{i}")
    reloj.avanzar(11)
    lim.registrar_fallo_de_token("nueva")
    assert len(lim._fallos) == 1
