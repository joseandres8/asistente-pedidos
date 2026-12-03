---
author: Jose Andres
branch: fix-evaluacion-windows
status: in-progress
---
# Arreglo: la evaluación falla en Windows antes de guardar

## Intent
En Windows no se puede borrar la carpeta temporal mientras ChromaDB mantiene un archivo abierto.
La excepción salta al salir de `with tempfile.TemporaryDirectory()` en `tests/evaluacion.py`,
antes de `guardar()`: una evaluación real gastaría en la API y perdería los resultados.

## Scope
Dentro: la carpeta temporal de `main()` en `tests/evaluacion.py`.
Fuera: ejecutar la evaluación real, el umbral, el prompt, el CI en Windows.

## Checklist
- [x] `ignore_cleanup_errors=True` — prueba: `test_ejecucion_completa_con_cliente_falso` falla antes y pasa después en Windows
  - Descartado: guardar dentro del `with`; salvaría los resultados, pero el programa seguiría terminando con error.
  - Coste: en Windows pueden quedar restos en la carpeta temporal del sistema.
- [x] Batería completa — prueba: `python -m pytest`

## Evidence
- Antes del cambio (Windows 11, Python 3.14.7, sobre `82586c2`): 330 passed, 1 failed (`PermissionError: [WinError 32]`).
- Después del cambio (mismo equipo): `python -m pytest` 331 passed, incluido el que fallaba.
- `rsc risk`: tier 1 (1 revisor). Revisor con contexto limpio: **no ejecutado**.
- No ejecutado: evaluación con la API real, tests en Linux (los hará el CI en el PR).

## Next
PR contra `main`, sin revisor independiente por decisión del usuario. Esperar el CI y fusionar.
