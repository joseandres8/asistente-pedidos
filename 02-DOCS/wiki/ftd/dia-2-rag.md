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
- [x] Probar el modelo real (`embeber_con_fastembed`) y calibrar `UMBRAL_DISTANCIA`
  - El modelo carga (dim 384). Hosts necesarios añadidos al entorno: `cas-server.xethub.hf.co` y `us.aws.cdn.hf.co`.
  - `UMBRAL_DISTANCIA = 0.76`, medido con 8 preguntas (ver Evidence). Margen pequeño: revisar con las 20 preguntas de evaluación.

## Evidence
- 2026-12-01 `python -m pytest`: 26 passed (16 del día 1 + 10 de `test_rag`), Python 3.13.
- El embebedor falso solo compara palabras exactas: los tests prueban la tubería, no la calidad semántica.

- 2026-12-03 modelo real, 12 fragmentos indexados. Mejor fragmento y distancia (el correcto en las 5 con respuesta):
  - ¿Cómo lavo el maillot? → lavado.md#Maillots 0.348
  - ¿Puedo meter el culotte en la secadora? → lavado.md#Culottes 0.310
  - ¿Cuántos días tengo para cambiar la talla? → cambios.md#Plazo 0.444
  - ¿Cómo me mido el pecho? → tallas.md#Cómo medirte 0.488
  - ¿Quién aprueba los cambios? → cambios.md#Cómo se tramita 0.735
  - Sin relación (deben quedar vacías): tiempo 0.853, receta 0.796, fútbol 0.877.
  - 0.76 queda entre el acierto más lejano (0.735) y la pregunta sin relación más cercana (0.796).

## Next
Día 3. Antes de cerrar el proyecto, revisar el umbral con las 20 preguntas de evaluación.
