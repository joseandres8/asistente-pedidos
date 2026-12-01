---
author: Jose Andres
branch: dia-2-rag
status: in-progress
---
# Día 2: RAG con citas

## Intent
Buscar en los 3 documentos y devolver fragmentos con archivo y sección (caso 1 de la especificación).

## Scope
Dentro: `app/rag.py`, `tests/test_rag.py`.
Fuera: llamada a Claude, bucle de herramientas, `/chat` (día 3 en adelante), `config.py`.

## Checklist
- [x] Trocear por secciones `##` (`trocear`) — test pasa
  - Descartado: trozos de tamaño fijo, porque cortan frases y empeoran la cita.
- [x] Indexar en ChromaDB, idempotente y sin restos (`indexar`) — test pasa
- [x] Buscar con umbral; vacío si nada es cercano (`buscar`) — test pasa
- [x] Citas sin repetir, `archivo#sección` (`formatear_fuentes`) — test pasa
- [x] Embebedor inyectable; los tests usan uno falso, sin red ni modelo
- [ ] Probar el modelo real (`embeber_con_fastembed`) y calibrar `UMBRAL_DISTANCIA`
  - Bloqueado: en la sesión de nube `huggingface.co` no es alcanzable. Se creó el entorno `asistente-pedidos` con ese host permitido; hay que abrir una sesión nueva en él.
  - `UMBRAL_DISTANCIA = 0.6` es provisional, no medido.

## Evidence
- 2026-12-01 `python -m pytest`: 26 passed (16 del día 1 + 10 de `test_rag`), Python 3.13.
- El embebedor falso solo compara palabras exactas: los tests prueban la tubería, no la calidad semántica.

## Next
Sesión nueva en el entorno `asistente-pedidos`: descargar el modelo, medir distancias con preguntas reales y fijar el umbral. Después, día 3.
