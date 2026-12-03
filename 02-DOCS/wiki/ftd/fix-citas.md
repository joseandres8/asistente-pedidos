---
author: Jose Andres
branch: fix-citas
status: in-progress
---
# Citas: solo las que la respuesta usa

## Intent
`/chat` devolvía en `fuentes` todo lo que encontraba la búsqueda. En la evaluación real, D6-D8 respondían
"no lo sé" y adjuntaban citas que no respaldaban nada.

## Scope
Dentro: filtro de `fuentes` en `app/agent.py`, prompt, comprobador de los casos sin respuesta, tests, README.
Fuera: umbral, respuesta estructurada, comprobar que el fragmento respalde cada frase.

## Checklist
- [x] `fuentes` = recuperadas y citadas literalmente en el texto — prueba: tests nuevos en `tests/test_agent.py`
  - Descartado: detectar "no lo sé" (frágil); declaración estructurada (cambia el bucle); bajar el umbral.
  - Riesgo: una respuesta correcta sin cita sale con `fuentes` vacío.
- [x] El prompt exige copiar la cita tal cual y no citar si no sabe
- [x] D6-D8 fallan si devuelven fuentes — prueba: test en `tests/test_evaluacion.py`
- [x] Batería completa — prueba: `python -m pytest`
- [x] Tanda con la API real (aprobada) — `docs/evaluacion-resultados.md`

## Evidence
- Antes del cambio: 4 tests nuevos fallan, 331 pasan. Después: `python -m pytest` 335 passed (Windows, Python 3.14.7).
- Prompt: cambio visible en el diff de `app/agent.py`; su efecto en el modelo real **no está medido**.
- Controles: build de Docker no ejecutado en local (lo hace el CI); seguridad: sin cambios en permisos ni entradas, diff sin claves; auditoría de dependencias no ejecutada.
- `rsc risk`: tier 1. Revisor con contexto limpio: **no ejecutado**.

- 2026-12-03 tanda real (`claude-haiku-5-5`): 20/20, fuente correcta 5/5, D6-D8 con `fuentes` vacías (leídas completas), 0,0076 USD, sin errores de API.
  - D8 no llegó a buscar en los documentos (por sus tokens, una sola llamada): ahí el filtro no intervino.

## Next
Fusionar el PR #8.
