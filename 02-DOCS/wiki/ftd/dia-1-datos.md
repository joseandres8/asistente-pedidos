---
author: Jose Andres
branch: dia-1-datos
status: in-progress
---
# Día 1: datos y documentos

## Intent
Base de datos SQLite con el esquema de la especificación, datos demo inventados
(3 clientes, 10 pedidos con fechas relativas a hoy, incluido el 1042) y los tres
documentos que usará el RAG del día 2.

## Scope
Dentro: `app/db.py` (esquema + insertar/listar), `app/datos_demo.py`,
`data/documentos/{lavado,tallas,cambios}.md`, tests.
Fuera: `config.py`, consultas por cliente (día 3), RAG (día 2), front (React, tras día 4).

## Checklist
- [x] Esquema con 4 tablas, FK y CHECK de estados — test_db pasa
  - Fechas como texto ISO: los adaptadores de fecha de sqlite3 están obsoletos desde 3.12.
  - registro.cliente_id sin FK: hay que registrar intentos con ids inexistentes.
- [x] Datos demo deterministas (`hoy` inyectado), idempotentes — test_datos_demo pasa
- [x] 3 documentos con secciones `##`; cambios.md con regla de 30 días — test_documentos pasa
- [x] `python -m app.datos_demo` crea data/rampa.db — salida observada
- [x] `python -m pytest` completo en verde
- [x] Revisión: `rsc risk` dio tier 2 por CREATE TABLE (esquema nuevo, sin datos previos) y por mezclar arnés y código. Decisión del usuario (2026-12-01): dos commits separados (arnés / código) y un revisor, sin escalar a ASDD. Revisión hecha: sin fallos, 3 detalles menores anotados abajo.

## Evidence
- 2026-11-30 `python -m pytest -v`: 16 passed in 0.85s (6 test_db, 5 test_datos_demo, 4 test_documentos, 1 test_salud).
- 2026-11-30 `python -m app.datos_demo`: "Base demo creada en data\rampa.db"; pedido 1042 = entregado, fecha_entrega 2026-11-20 (hoy − 10).
- `git status`: data/rampa.db no aparece (ignorado por `*.db`).
- `rsc risk`: tier 2, reviewers 3, human approval required. Clases: migrations (app/db.py), secrets (01-TOOLS/_TEMPLATE/.env.example), harness.

- 2026-12-01 revisión: SQL solo en db.py y parametrizado; .env y *.db ignorados (`git check-ignore`); 16 passed tras actualizar rsc a 4.2.2.
- Detalles menores: `fecha_entrega` mezcla fecha real y estimada (documentado); parámetro `id` tapa el builtin; `listar_pedidos` no filtra por cliente (se hará en el día 3 con el `cliente_id` de la sesión).

## Next
Crear repo público en GitHub tras escanear secretos con gitleaks; después, día 2 (RAG).

## Decisiones fuera del día 1 (a recordar)
- Front: React/Vite en `frontend/`, después del día 4 (elegido por el usuario frente a HTML simple).
- README bilingüe ES/EN. Repo público en GitHub.
- Presupuesto de API para la evaluación: preguntar en el día 5.
