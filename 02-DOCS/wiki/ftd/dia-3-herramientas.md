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
- [x] Probar `/chat` con uvicorn y modelo de embeddings real (hasta la llamada a Anthropic)
- [ ] Probar `/chat` con una clave válida de Anthropic
- [x] Revisión exigente del día (docs/PROMPTS.md). Arreglados con test: ids fuera de rango (500 → 422 / error controlado), respuesta vacía (mensaje fijo + registro `respuesta_vacia`), `tool_use` sin bloques de herramienta. Test de fuentes reforzado.
  - Pendiente, anotado para otros días: el registro no distingue pedido ajeno de inexistente y puede inflarse (día 4); sin timeout ni límite por cliente en la API (día 5); sin 503 propio: si falta configuración la app ya no arranca (hecho con `lifespan`, tras la verificación).

## Evidence
- 2026-12-03 `python -m pytest`: 81 passed (26 de los días 1-2 + 55 del día 3), Python 3.13. Antes de la revisión: 68.
- Test pedido en el plan: un cliente no puede ver el pedido de otro, comprobado en la herramienta, en el agente y en `/chat`, incluso si el modelo pasa `cliente_id` en los argumentos.
- Los tests usan umbral propio del embebedor falso (0.9); el de producción (0.76) no se ejercita con el modelo real en tests.
- 2026-12-03 verificación en Python 3.14.6: 84 passed (también en 3.13).
- 2026-12-03 `uvicorn` real con modelo de embeddings real y clave falsa: /salud 200; sin cabecera 422; cliente 99 → 401; cabecera enorme 422; petición válida → indexa 12 fragmentos en 1,5 s y la llamada a Anthropic devuelve 401 → /chat responde 502 y el log dice `AuthenticationError (estado 401)`. Sin variables, el arranque falla con `Falta la variable de entorno ANTHROPIC_MODEL`.
- **Sin verificar:** la respuesta real de Claude (no hay clave válida en la sesión); /chat de principio a fin con la API real.
- Umbral con el modelo real y 26 preguntas: top1 correcto en 12/15 con respuesta (distancias 0.250–0.630); 2 de los fallos tienen el fragmento esperado en el puesto 2-3 (tablas de tallas) y 1 ("¿Qué hago para que me cambien la talla?") no lo tiene ni en el top 3. 5 de 11 preguntas sin relación quedan dentro de 0.76 (mín. 0.466). 0.76 no separa los dos grupos.

## Next
Probar `/chat` con clave real; decidir qué hacer con la recuperación (ver Evidence: umbral y 3 de 15 top1 incorrectos); después, día 4 (cambio de talla con aprobación) en una rama nueva.
