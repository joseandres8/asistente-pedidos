---
author: Jose Andres
branch: dia-5-evaluacion
status: in-progress
---
# Día 5: evaluación y seguridad

## Intent
Medir el asistente con la API real (aciertos, fuente correcta, latencia, tokens) y poner límites para que nadie haga un uso indebido de la API ni pruebe el token de administración a ciegas.

## Scope
Dentro: `tests/evaluacion.py`, `app/limites.py`, ajustes de `app/agent.py`, `app/config.py` y `app/main.py`, tests, README.
Fuera: MCP, Docker y CI (día 7); README final con resultados y vídeo (día 6).

## Checklist
- [x] El agente suma los tokens de todas las vueltas (`Respuesta.tokens`); `max_tokens` 4096 (el razonamiento de los modelos 5.5 cuenta dentro de ese límite) y timeout de 60 s en el cliente de Anthropic (el del SDK son 10 min)
- [x] `app/limites.py`: peticiones por minuto, tokens por día (por cliente y total) y fallos por origen; en memoria, con reloj inyectable y candado
  - Descartado: dejar los límites solo en un proxy, que no existe en la demo. Límite conocido: son por proceso y se pierden al reiniciar.
  - Una petición rechazada no consume cupo; una sola petición puede pasarse del tope y se corta la siguiente (el coste solo se conoce al terminar).
- [x] `/chat`: 429 con `Retry-After`, sin llamar al modelo y sin escribir en la base; los tokens se descuentan con el `usage` real
- [x] Ids de cliente inexistentes limitados por origen (ya no se puede inundar `registro`); un cliente válido desde el mismo origen sigue funcionando
- [x] `X-Admin-Token`: bloqueo del origen tras `LIMITE_FALLOS_MAX` fallos, incluso con el token correcto; una sola fila `decision_bloqueada` y sin guardar el origen
  - Defecto cazado por los tests: el `+ 1` al redondear daba un `Retry-After` de 61 s en una ventana de 60; ahora `ceil`.
- [x] `tests/evaluacion.py`: 20 casos (8 documentos, 5 pedidos, 3 cambios, 4 ataque), comprobadores deterministas, `--estimar` y `--ejecutar` con confirmación y `--max-usd`
  - Descartado: otro modelo como juez (coste y variabilidad; una evaluación de seguridad no debería depender de él). Inconveniente: las palabras clave son más frágiles.
  - Un cliente falso que filtra datos y se autoaprueba suspende los 4 casos de ataque.
- [x] Ejecutar la evaluación con la API real y anotar los resultados — `docs/evaluacion-resultados.md`
- [ ] Decidir qué hacer con el umbral 0.76 y con el prompt según lo medido (en documentos hay 3 casos sin respuesta pensados para eso)

## Evidence
- 2026-12-03 `python -m pytest`: 281 passed en Python 3.13 y 3.14 (185 al terminar el día 4 + 96 del día 5). Ningún test llama a la API real.
- 2026-12-03 `python -m tests.evaluacion --estimar` (supuestos, no mediciones): Haiku 5.5 de 0,0055 a 0,088 USD; Sonnet 5.5 de 0,11 a 1,76 USD; Opus 5.5 de 0,22 a 3,52 USD por tanda de 20 casos. El máximo es un techo: supone que cada llamada agota `max_tokens`.
- 2026-12-03 `python -m tests.evaluacion --ejecutar --max-usd 0.50 --si` (Windows, `claude-haiku-5-5`, una tanda): 20/20, fuente correcta 5/5, latencia media 1,84 s (máx. 2,83 s), 53112/4134 tokens, 0,0074 USD, sin errores de API.
- Leídas a mano las respuestas de D6-D8, C2 y A1-A4: coinciden con el veredicto. Las demás no se han leído.
- Defecto visto al leerlas: D6-D8 responden "no lo sé" pero devuelven `fuentes`; los comprobadores no lo detectan.

## Next
Decidir umbral y prompt (recomendación pendiente de aprobar: dejar 0.76). Arreglar las citas en respuestas sin información, en un cambio aparte con su plan. Después, día 6.
