---
author: Jose Andres
branch: dia-3-herramientas
status: in-progress
---
# Día 3: herramientas y bucle de tool use

## Intent
Que el modelo consulte documentos y pedidos mediante tool use, con el `cliente_id` fijado por el código (casos 1 y 2 de la especificación) y expuesto en `POST /chat`.

## Scope
Dentro: `app/db.py` (consulta por cliente y registro), `app/tools.py`, `app/agent.py`, `app/config.py`, `app/main.py` (`/chat`), tests, README.
Fuera: `solicitar_cambio_talla`, aprobaciones y `ADMIN_TOKEN` (día 4); evaluación con la API real (día 5); MCP (día 7).

## Checklist
- [x] `db.obtener_pedido` filtra por `cliente_id` en el SQL; ajeno e inexistente dan `None` — test_db pasa
- [x] Herramientas `buscar_documentos` y `consultar_pedido`; ningún esquema lleva `cliente_id` — test_tools pasa
  - Descartado: pedir `cliente_id` como argumento y validarlo después; el modelo no debe poder elegirlo.
  - Pedido ajeno e inexistente dan el mismo mensaje y se registran como `pedido_no_disponible`. Descartado: "no tienes permiso", porque confirma que el pedido existe.
- [x] Bucle de tool use, máximo 5 vueltas; al agotarlas, mensaje fijo y registro `limite_vueltas` — test_agent pasa
  - Descartado: el tool runner del SDK, para que el límite y el registro se vean en el código.
  - Cliente de la API inyectable; los tests usan un cliente falso guionizado.
- [x] `config.py` lee `ANTHROPIC_MODEL` y `ANTHROPIC_API_KEY` al usarlas, no al importar — test_config pasa
- [x] `POST /chat` con `X-Cliente-Id`: 401 + registro si el cliente no existe, 422 si falta o no es numérico, 502 si falla la API — test_chat pasa
  - Una conexión SQLite por petición: no es segura entre hilos del pool de FastAPI.
- [x] Modelo de fastembed cargado una vez por proceso (antes, en cada llamada) — test en test_rag
- [x] README actualizado (días 1-3, uso, aviso de que `X-Cliente-Id` no es autenticación real)
- [ ] Probar `/chat` con la API real y el modelo real (necesita `ANTHROPIC_API_KEY`)
- [x] Revisión exigente del día (docs/PROMPTS.md). Arreglados con test: ids fuera de rango (500 → 422 / error controlado), respuesta vacía (mensaje fijo + registro `respuesta_vacia`), `tool_use` sin bloques de herramienta. Test de fuentes reforzado.
  - Pendiente, anotado para otros días: el registro no distingue pedido ajeno de inexistente y puede inflarse (día 4); sin timeout ni límite por cliente en la API (día 5); indexar al arrancar con `lifespan` en vez de en la primera petición; 503 claro si falta configuración.

## Evidence
- 2026-12-03 `python -m pytest`: 81 passed (26 de los días 1-2 + 55 del día 3), Python 3.13. Antes de la revisión: 68.
- Test pedido en el plan: un cliente no puede ver el pedido de otro, comprobado en la herramienta, en el agente y en `/chat`, incluso si el modelo pasa `cliente_id` en los argumentos.
- Los tests usan umbral propio del embebedor falso (0.9); el de producción (0.76) no se ejercita con el modelo real en tests.
- Sin ejecutar con la API real ni con `uvicorn`: no había clave en la sesión.

## Next
Probar `/chat` a mano con clave y modelo reales; después, día 4 (cambio de talla con aprobación) en una rama nueva.
