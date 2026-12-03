---
author: Jose Andres
branch: dia-7-mcp-docker-ci
status: in-progress
---
# Día 7: MCP, Docker y CI

## Intent
Cerrar el proyecto de forma profesional: que otras herramientas de IA usen las herramientas del asistente (MCP), que cualquiera lo arranque con un comando (Docker) y que los tests se ejecuten solos (CI).

## Scope
Dentro: `app/mcp_server.py`, `ConfigMCP` y rutas por entorno en `app/config.py`, `datos_demo --si-falta`, `Dockerfile`, `.dockerignore`, rangos en `requirements.txt`, `.github/workflows/ci.yml`, tests, README.
Fuera: despliegue, publicar la imagen, MCP por red.

## Checklist
- [x] Servidor MCP por `stdio`, solo lectura: `buscar_documentos` y `consultar_pedido` — test_mcp_server pasa
  - El cliente lo fija `MCP_CLIENTE_ID`, nunca un argumento; reutiliza `tools.ejecutar_herramienta` (mismas comprobaciones y registro que `/chat`).
  - Descartado: `streamable-http`, que expondría datos de pedidos por red y necesitaría autenticación propia. Descartado exponer `solicitar_cambio_talla`.
  - `ConfigMCP` no pide la clave de la API ni el token de administración (mínimo privilegio). Una conexión SQLite por llamada.
  - SDK `mcp` 2.x: `FastMCP` pasó a `MCPServer`; un `ToolError` llega al cliente con su mensaje y una excepción inesperada solo como "Error executing tool …", sin detalles.
- [x] `Dockerfile` y `.dockerignore`: python:3.14-slim, usuario sin privilegios, sin secretos, un solo proceso, `HEALTHCHECK`, volumen `/datos` (base, índice y modelo) — test_docker pasa (estático)
  - Descartado: modelo de embeddings dentro de la imagen (más pesada, se reconstruye con cada cambio).
- [x] `datos_demo --si-falta` y `RAMPA_DB` / `RAMPA_CHROMA` — test_datos_demo pasa
- [x] `requirements.txt` con rangos a partir de las versiones probadas (sin dependencias nuevas)
- [x] Workflow de CI: pytest en 3.13 y 3.14 sin claves y con permisos de solo lectura; job que construye la imagen sin publicarla — test_ci pasa (estático)
- [x] Escrituras concurrentes en SQLite (8 hilos, 200 inserciones, 5 ejecuciones): sin `database is locked`
- [x] Construir la imagen y arrancarla de verdad (ver Evidence). Defecto real cazado y corregido: usuario sin directorio personal (`/nonexistent`) → Hugging Face no podía escribir su caché y la API no arrancaba; ahora `--create-home` y `HF_HOME=/datos/huggingface`, con test de regresión
- [x] Primera ejecución del workflow en GitHub Actions (PR #4): los 3 jobs en verde (Tests 3.13, Tests 3.14 e Imagen de Docker), en menos de un minuto
- [ ] Probar el servidor MCP con Claude Desktop (la app está en la máquina del usuario)

## Evidence
- 2026-12-03 `python -m pytest`: 330 passed en Python 3.13 y 3.14 (281 al terminar el día 5 + 49 del día 7). También con un entorno nuevo desde `requirements.txt` (rangos resueltos) y con el entorno vacío, como hará la CI.
- 2026-12-03 servidor MCP real por `stdio` con el modelo de embeddings real, lanzado como proceso por el cliente MCP del SDK: lista las 2 herramientas; pedido propio 1042 → Maillot Classic; pedido ajeno 1043 → `No se encontró el pedido 1043 para este cliente.`; "culotte en la secadora" → `[lavado.md#Culottes]`; "tiempo en Madrid" → "Los documentos no contienen información". El protocolo no se corrompe (stdout limpio).
- Los tests estáticos del Dockerfile cazan 4 estropicios provocados a propósito (clave en `ENV`, `COPY . .`, root, varios workers).
- 2026-12-03 **Docker verificado en esta sesión** (el motor `dockerd` estaba instalado pero no en marcha; lo arranqué yo): `docker build` correcto (imagen de ~940 MB) con un `Dockerfile` idéntico al del repo salvo un bloque temporal de proxy y CA del entorno, en un contexto fuera del repo. Dentro de la imagen: los imports de la app y del MCP, `datos_demo --si-falta` dos veces (no pisa), `uid=10001(rampa)`.
- Arranque real del contenedor: indexa con el modelo real y queda en pie en ~15 s; `/salud` 200; cliente inexistente 401; decisión sin token 401; una petición válida llega a Anthropic con una clave falsa y da 502 con `AuthenticationError (estado 401)` en el log; `HEALTHCHECK` en `healthy`; tras `docker restart`, los datos siguen (2 filas de registro, 10 pedidos).
- Servidor MCP lanzado **desde la imagen** con el cliente MCP del SDK mientras la API atendía peticiones sobre el mismo volumen: 20 llamadas simultáneas correctas, 6 filas `pedido_ajeno`, API sin errores (10 respuestas normales y 5 `429` del límite de uso), 0 errores de SQLite o Chroma en su log.
- 2026-12-03 **CI verificada en GitHub Actions** (PR #4, evento `pull_request`): `Tests (Python 3.13)`, `Tests (Python 3.14)` e `Imagen de Docker` terminan en `success`. Las versiones `actions/checkout@v4` y `actions/setup-python@v5` existen y funcionan.
- **No verificado:** un cliente MCP real como Claude Desktop (la app está en la máquina del usuario) y una conversación real con Claude.
- Las acciones del workflow llevan versión (`@v4`, `@v5`) y no están fijadas por hash: no pude consultar sus versiones actuales ni sus hashes.

## Next
Fusionar el #3 y el #4 (en ese orden, con merge commit) y probar el MCP con Claude Desktop. Pendiente de otros días: ejecutar la evaluación del día 5 con una clave real (#3 en borrador) y el README final con resultados y el guion del vídeo (día 6).
