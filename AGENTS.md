# Instrucciones del proyecto

Lee `docs/OBJETIVO.md` y `docs/ESPECIFICACION.md` antes de cambiar código.

## Stack
Python 3.14, FastAPI, SQLite (sqlite3 estándar), ChromaDB, fastembed, SDK `anthropic`, pytest.

## Forma de trabajar
- Primero propón un plan y espera mi aprobación.
- Cambios pequeños, un día del plan cada vez. No adelantes trabajo.
- Cada función nueva lleva su test. Ejecuta `python -m pytest` antes de dar algo por hecho.
- Los tests no llaman a la API real: usa un cliente falso.
- Explícame cada decisión y la alternativa descartada, en español y breve.
- No añadas dependencias ni frameworks de agentes sin preguntar.

## Código
- Tipado, funciones cortas, nombres de dominio en español.
- El SQL solo vive en `app/db.py` y siempre con parámetros.
- El modelo se lee de `ANTHROPIC_MODEL`.

## Seguridad
- No leas ni muestres `.env`. No escribas claves en el código.
- Los permisos se comprueban en el código, nunca solo en el prompt.
- El `cliente_id` viene de la sesión, nunca de un argumento elegido por el modelo.
- El modelo no puede aprobar cambios.
