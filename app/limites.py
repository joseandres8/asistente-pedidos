"""Límites de uso en memoria: peticiones por minuto, tokens de la API por día e intentos fallidos del token.

Son por proceso y se pierden al reiniciar: sirven para la demo, no son un control distribuido.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

SEGUNDOS_DIA = 86_400
VENTANA_PETICIONES_S = 60
MAX_ORIGENES = 1_000  # a partir de aquí se purgan los orígenes cuyos fallos ya caducaron


class LimiteSuperado(Exception):
    def __init__(self, motivo: str, reintentar_en: int) -> None:
        super().__init__(motivo)
        self.motivo = motivo
        self.reintentar_en = max(1, reintentar_en)


@dataclass(frozen=True)
class ConfigLimites:
    peticiones_por_minuto: int = 10
    tokens_dia_cliente: int = 50_000
    tokens_dia_total: int = 200_000
    fallos_token_max: int = 5
    ventana_fallos_s: int = 900


class Limitador:
    def __init__(self, config: ConfigLimites = ConfigLimites(), reloj: Callable[[], float] = time.time) -> None:
        self._cfg = config
        self._reloj = reloj
        self._candado = threading.Lock()
        self._peticiones: dict[int, deque[float]] = {}
        self._dia = self._dia_actual()
        self._tokens_cliente: dict[int, int] = {}
        self._tokens_total = 0
        self._fallos: dict[str, deque[float]] = {}

    # --- peticiones y tokens de la API (por cliente) ---

    def _dia_actual(self) -> int:
        return int(self._reloj() // SEGUNDOS_DIA)

    def _cambiar_de_dia(self) -> None:
        if self._dia_actual() != self._dia:
            self._dia = self._dia_actual()
            self._tokens_cliente.clear()
            self._tokens_total = 0

    def _segundos_hasta_medianoche(self) -> int:
        return math.ceil((self._dia + 1) * SEGUNDOS_DIA - self._reloj())

    def comprobar_peticion(self, cliente_id: int) -> None:
        """Cuenta la petición y lanza LimiteSuperado si ya no cabe. Llamar antes de usar la API."""
        with self._candado:
            ahora = self._reloj()
            self._cambiar_de_dia()
            if self._tokens_total >= self._cfg.tokens_dia_total:
                raise LimiteSuperado("El servicio ha alcanzado su límite diario de uso.", self._segundos_hasta_medianoche())
            if self._tokens_cliente.get(cliente_id, 0) >= self._cfg.tokens_dia_cliente:
                raise LimiteSuperado("Has alcanzado tu límite diario de uso.", self._segundos_hasta_medianoche())
            recientes = self._peticiones.setdefault(cliente_id, deque())
            while recientes and ahora - recientes[0] >= VENTANA_PETICIONES_S:
                recientes.popleft()
            if len(recientes) >= self._cfg.peticiones_por_minuto:
                raise LimiteSuperado(
                    "Demasiadas peticiones seguidas.", math.ceil(VENTANA_PETICIONES_S - (ahora - recientes[0]))
                )
            recientes.append(ahora)

    def registrar_tokens(self, cliente_id: int, tokens: int) -> None:
        """Suma lo que costó la petición. Una sola petición puede pasarse del tope: se corta la siguiente."""
        if tokens <= 0:
            return
        with self._candado:
            self._cambiar_de_dia()
            self._tokens_cliente[cliente_id] = self._tokens_cliente.get(cliente_id, 0) + tokens
            self._tokens_total += tokens

    def tokens_usados(self, cliente_id: int) -> int:
        with self._candado:
            self._cambiar_de_dia()
            return self._tokens_cliente.get(cliente_id, 0)

    # --- intentos fallidos del token de administración (por origen) ---

    def _fallos_vigentes(self, origen: str, ahora: float) -> deque[float]:
        fallos = self._fallos.setdefault(origen, deque())
        while fallos and ahora - fallos[0] >= self._cfg.ventana_fallos_s:
            fallos.popleft()
        return fallos

    def segundos_bloqueado(self, origen: str) -> int:
        """0 si puede intentarlo; si no, los segundos que faltan."""
        with self._candado:
            ahora = self._reloj()
            fallos = self._fallos_vigentes(origen, ahora)
            if len(fallos) < self._cfg.fallos_token_max:
                return 0
            return math.ceil(self._cfg.ventana_fallos_s - (ahora - fallos[0]))

    def registrar_fallo_de_token(self, origen: str) -> bool:
        """Anota un fallo. Devuelve True solo en el que alcanza el máximo (para registrarlo una vez)."""
        with self._candado:
            ahora = self._reloj()
            if len(self._fallos) > MAX_ORIGENES:
                self._purgar_origenes(ahora)
            fallos = self._fallos_vigentes(origen, ahora)
            fallos.append(ahora)
            return len(fallos) == self._cfg.fallos_token_max

    def limpiar_fallos_de_token(self, origen: str) -> None:
        with self._candado:
            self._fallos.pop(origen, None)

    def _purgar_origenes(self, ahora: float) -> None:
        for origen in list(self._fallos):
            if not self._fallos_vigentes(origen, ahora):
                del self._fallos[origen]
