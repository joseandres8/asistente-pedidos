---
author: Jose Andres
branch: dia-4-aprobacion
status: in-progress
---
# Día 4: cambio de talla con aprobación humana

## Intent
Casos 3, 4 y 5 de la especificación: el modelo prepara una solicitud `pendiente` tras comprobar la política; solo una persona la aprueba o la rechaza; los intentos indebidos se rechazan y se registran.

## Scope
Dentro: `app/cambios.py`, `app/db.py` (solicitudes), `app/tools.py` (`solicitar_cambio_talla`), `app/config.py` (`ADMIN_TOKEN`), `app/main.py` (endpoint de decisión), prompt, tests, README.
Fuera: límite de intentos del token y rate limit por cliente (día 5); evaluación con la API real y umbral (día 5); MCP (día 7).

## Checklist
- [x] Funciones de `solicitudes` en `db.py`; `decidir` solo si sigue `pendiente` — test_db pasa
- [x] Reglas puras en `cambios.py`: entregado, 30 días o menos (inclusive), talla S/M/L/XL distinta de la actual, sin solicitud activa — test_cambios pasa (1041 en el límite, 1040 fuera)
  - Descartado: dejar que el modelo decida el plazo; las reglas se comprueban en el código.
- [x] Herramienta `solicitar_cambio_talla`; `cliente_id` del contexto, nunca de los argumentos — test_tools pasa
  - Una solicitud activa por pedido (`pendiente` o `aprobada`; una `rechazada` permite pedir otra), garantizada también por un índice único parcial. Descartado: solo comprobarlo en Python, porque dos peticiones simultáneas podrían colarse.
- [x] Registro: `pedido_ajeno` ≠ `pedido_inexistente` (el modelo recibe el mismo mensaje), `cambio_rechazado`, `solicitud_creada`, `herramienta_desconocida`, detalle recortado a 200 caracteres (puntos 3 y 4 de la revisión del día 3)
- [x] `POST /solicitudes/{id}/decision`: `X-Admin-Token` con `hmac.compare_digest`, cuerpo `{"aprobar": bool}` estricto (`"yes"` y `1` dan 422), 401 / 404 / 409, token comprobado antes de revelar si la solicitud existe — test_decision pasa
  - `ADMIN_TOKEN` obligatorio al arrancar. Descartado: dejar el endpoint desactivado sin token, porque se olvida sin que nadie lo note.
  - Aprobar solo cambia el estado de la solicitud, no `pedidos.talla` (decisión del usuario, para no inventar comportamiento).
- [x] El modelo no tiene ninguna herramienta de aprobación (test sobre la lista y flujo completo cliente → solicitud → persona)
- [x] Prompt actualizado; README y esta nota
- [x] Revisión exigente del día 4. Arreglados con test: `repr(Config)` filtraba la clave de API y el token (`repr=False`); `ADMIN_TOKEN` de al menos 32 caracteres; `IntegrityError` solo se trata como carrera si hay solicitud activa; decisiones simultáneas con 8 hilos (gana una).
  - Decisión 3: el plazo se aplica al pedir, no al aprobar (documentado en el README).
  - Decisión 4: herramienta de solo lectura `consultar_solicitud`, filtrada por cliente (mini-paso aparte).
  - Anotado, sin tocar: token compartido sin identidad de quien decide; HTTPS en producción; `database is locked` bajo carga sin verificar (día 7); registro inflable por intentos de token (día 5).

## Evidence
- 2026-12-03 `python -m pytest`: 185 passed en Python 3.13 y 3.14 (142 al terminar el día 3 + 43 del día 4: 26 del plan, 17 de la revisión y `consultar_solicitud`).
- 2026-12-03 `uvicorn` real con la base demo: sin token 401, token incorrecto 401, `X-Cliente-Id` como credencial 401, aprobar 200, repetir 409, solicitud 77 404, `{"aprobar":"yes"}` 422. El registro guarda `decision_denegada` ×3, `solicitud_aprobada`, `decision_ya_tomada`, `decision_solicitud_inexistente`, sin el token.
- Sin verificar: una conversación real con Claude que cree la solicitud (no hay clave válida en la sesión).

## Next
Día 5: evaluación con la API real (20 casos), medir el prompt frente al umbral 0.76, límite de intentos del token y de peticiones por cliente, timeout de la API.
