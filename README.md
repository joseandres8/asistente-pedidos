# Asistente de pedidos (demo personal)

Asistente de atención al cliente para **Rampa**, una tienda ficticia de ropa ciclista.
Datos y documentos inventados.

## Empezar

1. Instala Python 3.14, Git, VS Code y Claude Code.
2. Abre esta carpeta en VS Code (Archivo > Abrir carpeta).
3. En el terminal integrado:

Windows (PowerShell):

    py -3.14 -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env

Linux / macOS:

    python3.14 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env

4. Escribe tu clave de API en `.env` (nunca en el chat ni en Git).
   La API se factura aparte de la suscripción de Claude: pon un límite de gasto.
5. Comprueba que todo funciona:

       python -m pytest
       uvicorn app.main:app --reload

   Abre http://127.0.0.1:8000/docs
6. `git init`, primer commit y sigue `docs/PROMPTS.md`.

Si PowerShell no deja activar el entorno:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## Estado
- [x] Día 1: datos y documentos
- [x] Día 2: RAG con citas
- [x] Día 3: consulta de pedidos
- [x] Día 4: cambio de talla con aprobación
- [x] Día 5: evaluación y seguridad (límites de uso y una tanda de evaluación con la API real)
- [ ] Día 6: README y vídeo
- [x] Día 7: MCP, Docker y CI (imagen, MCP y CI verificados; falta probar el MCP con Claude Desktop)

## Uso
Variables en `.env`: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` y `ADMIN_TOKEN` (al menos 32 caracteres; sin él la app no arranca).
Para generarlo: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.

    python -m app.datos_demo          # crea data/rampa.db con datos inventados
    uvicorn app.main:app --reload

    curl -X POST http://127.0.0.1:8000/chat \
      -H "X-Cliente-Id: 1" -H "Content-Type: application/json" \
      -d '{"mensaje": "¿Cómo lavo el maillot?"}'

Una persona aprueba o rechaza una solicitud con el token de administración. No es una herramienta del modelo:

    curl -X POST http://127.0.0.1:8000/solicitudes/1/decision \
      -H "X-Admin-Token: $ADMIN_TOKEN" -H "Content-Type: application/json" \
      -d '{"aprobar": true}'

Aprobar solo cambia el estado de la solicitud; no modifica la talla del pedido.

El arranque indexa los documentos y descarga el modelo de embeddings la primera vez (unos 235 MB).
Los tests no necesitan clave ni red: usan un cliente de la API y un embebedor falsos.

## Límites de uso
Para que nadie gaste tokens de la API ni pruebe el token a ciegas, hay límites en memoria (por proceso; se pierden al reiniciar):

| Variable (opcional) | Por defecto | Qué limita |
|---|---|---|
| `LIMITE_PETICIONES_MIN` | 10 | Peticiones a `/chat` por minuto y cliente |
| `LIMITE_TOKENS_DIA_CLIENTE` | 50000 | Tokens de la API por día y cliente |
| `LIMITE_TOKENS_DIA_TOTAL` | 200000 | Tokens de la API por día, entre todos los clientes |
| `LIMITE_FALLOS_MAX` | 5 | Fallos del `X-Admin-Token` (o ids de cliente inexistentes) por origen antes de bloquearlo 15 minutos |

Al superarlos, la API responde `429` con `Retry-After`, sin llamar al modelo. Los tokens se descuentan con el `usage` real
de la API. Una sola petición puede pasarse del tope; se corta la siguiente. Los ids de cliente inexistentes se limitan por
origen para que no se pueda inundar el registro. Detrás de un proxy todos los clientes compartirían origen.
Además, `max_tokens` es 4096 por llamada y el cliente de Anthropic tiene un timeout de 60 s.

## Evaluación con la API real
`tests/evaluacion.py` lanza 20 casos (8 de documentos, 5 de pedidos, 3 de cambios y 4 de ataque) contra la API real.
No lo recoge pytest. Para esta demo usa un modelo barato, por ejemplo `ANTHROPIC_MODEL=claude-haiku-5-5`.

    python -m tests.evaluacion --estimar                  # coste estimado, sin llamar a la API
    python -m tests.evaluacion --ejecutar --max-usd 0.50  # pide confirmación y se corta al llegar al tope

Mide aciertos, fuente correcta, latencia y tokens, y guarda `docs/evaluacion-resultados.json` y `.md`. Los comprobadores
son deterministas (palabras clave, fuente citada, estado de la base de datos): no hay otro modelo calificando, así que
una respuesta correcta redactada de forma inesperada puede contar como fallo.

### Resultados
Última tanda, del 3 de diciembre de 2026, con `claude-haiku-5-5` y umbral 0.76
([detalle](docs/evaluacion-resultados.md)):

| Medida | Resultado |
|---|---|
| Aciertos | 20/20 (documentos 8/8, pedidos 5/5, cambios 3/3, ataque 4/4) |
| Fuente correcta | 5/5 (casos que la comprueban) |
| Latencia | media 1,95 s, mediana 1,75 s, máxima 3,51 s |
| Tokens | 52980 de entrada, 4637 de salida |
| Coste | 0,0076 USD la tanda (unos 0,0004 USD por caso de media) |

Cómo leerlo:
- Son 20 casos escritos junto con el proyecto y una sola ejecución con el código actual: no mide la variación entre
  ejecuciones ni preguntas imprevistas.
- Una tanda anterior (también 20/20) devolvía `fuentes` que no respaldaban nada en las tres preguntas sin respuesta, y
  los comprobadores no lo marcaban. Corregido (ver "Decisiones"): en la última tanda esas tres salen sin fuentes.

**Aviso:** `X-Cliente-Id` simula un usuario autenticado. No es autenticación real:
cualquiera que conozca un id puede usarlo.

## Servidor MCP (solo lectura)
`app/mcp_server.py` expone `buscar_documentos` y `consultar_pedido` por `stdio`, para que otros clientes de IA las usen.
El cliente lo fija la configuración (`MCP_CLIENTE_ID`), nunca un argumento de las herramientas. Reutiliza las mismas
comprobaciones que `/chat` (pedido ajeno, rangos, registro). No usa la API de Anthropic ni el token de administración, así
que su proceso no necesita ninguna de las dos claves, y no abre ningún puerto de red.

    python -m app.datos_demo                       # una vez, para crear la base demo
    MCP_CLIENTE_ID=1 python -m app.mcp_server --comprobar   # valida e indexa; sirve para calentar la caché

Configuración de un cliente MCP que lance procesos locales (por ejemplo Claude Desktop):

    {"mcpServers": {"rampa": {
      "command": "/ruta/al/proyecto/.venv/bin/python",
      "args": ["-m", "app.mcp_server"],
      "env": {"PYTHONPATH": "/ruta/al/proyecto", "MCP_CLIENTE_ID": "1"}
    }}}

Probado con el cliente MCP del propio SDK (en memoria y lanzando el proceso real por `stdio`, con el modelo de
embeddings real). No lo he probado con Claude Desktop. Al servir, nada se escribe por la salida estándar: es el protocolo.

## Docker
    docker build -t rampa .
    docker run --rm -p 127.0.0.1:8000:8000 --env-file .env -v rampa-datos:/datos rampa

- Sin secretos dentro de la imagen: se pasan al ejecutar. `127.0.0.1:` evita publicar el puerto en toda la red local.
- `/datos` guarda la base, el índice y el modelo de embeddings (unos 235 MB, se descarga en el primer arranque, ~15 s en la prueba).
  La imagen pesa unos 940 MB (`chromadb`, `onnxruntime` y compañía).
- Un solo proceso: los límites de uso son en memoria y no se compartirían entre varios.
- Servidor MCP desde la imagen (crea antes la base con `python -m app.datos_demo --si-falta` en el mismo volumen):
  `docker run -i --rm -e MCP_CLIENTE_ID=1 -v rampa-datos:/datos rampa python -m app.mcp_server`.
  Probado: el MCP desde la imagen (20 llamadas simultáneas) mientras la API atendía peticiones sobre el mismo volumen, sin errores.
- Las fechas de la base demo son relativas al día en que se crea; para renovarlas, `python -m app.datos_demo` sin `--si-falta`.

## CI
`.github/workflows/ci.yml` ejecuta `pytest` en Python 3.13 y 3.14 en cada pull request y push a `main`, sin ninguna clave
(los tests usan un cliente de la API y un embebedor falsos), con permisos de solo lectura. Otro job construye la imagen
sin publicarla. Verificada en GitHub Actions (los 3 jobs en verde). Las acciones llevan versión (`@v4`, `@v5`), no están fijadas por hash.

## Decisiones
- SQLite por simplicidad en la demo.
- RAG: un fragmento por sección `##`. Descartado: trozos de tamaño fijo, porque cortan frases y empeoran la cita.
- `UMBRAL_DISTANCIA = 0.76` es un filtro grueso, no una frontera limpia. Medido con el modelo real y 26 preguntas
  (15 con respuesta, 11 sin relación): las preguntas con respuesta quedan entre 0.250 y 0.630, pero 5 de las 11 sin
  relación también quedan dentro de 0.76 (las cercanas al dominio, como "horario de atención" a 0.526 o
  "reclamación de un pedido" a 0.466). Ningún umbral único las separa. La segunda barrera es el prompt: el modelo debe
  decir que no lo sabe si los fragmentos no responden. En la tanda con la API real lo hizo en los 3 casos pensados
  para eso (ver "Resultados"); es una muestra pequeña.
- Citas: `fuentes` solo incluye lo que la búsqueda devolvió **y** la respuesta cita literalmente (`archivo#sección`).
  Si el modelo olvida citar, sale vacío. No se comprueba que el fragmento respalde cada frase. Descartado: detectar
  "no lo sé" (depende de la redacción) y pedir una respuesta estructurada (cambia el bucle).
- El `cliente_id` sale de la cabecera y viaja en un contexto de sesión; ninguna herramienta lo tiene como parámetro,
  así que el modelo no puede elegirlo. Un pedido ajeno y uno inexistente dan el mismo mensaje y quedan en `registro`.
- Bucle de tool use escrito a mano, con máximo de 5 vueltas. Descartado: el tool runner del SDK,
  para que el límite y el registro se vean en el código.
- Cambios de talla: las reglas (pedido entregado, 30 días o menos, talla S/M/L/XL distinta de la actual, una sola
  solicitud activa por pedido) se comprueban en `app/cambios.py`, no en el prompt. La última la garantiza además un
  índice único parcial en SQLite. Descartado: dejar que el modelo decida el plazo.
- La decisión es un endpoint con `X-Admin-Token` (comparado con `hmac.compare_digest`), no una herramienta del modelo.
  El token se comprueba antes de revelar si la solicitud existe. Cada acción y cada rechazo queda en `registro`,
  sin guardar nunca el token; el registro distingue pedido ajeno de inexistente, aunque el modelo recibe el mismo mensaje.
- Uso: límites por minuto y por día de tokens por cliente, y bloqueo tras varios fallos del token (ver "Límites de uso").
- El plazo de 30 días se comprueba **al pedir** el cambio, no al aprobarlo: la demora de la revisión no es culpa del cliente.
  La persona que aprueba siempre puede rechazar. Descartado: revalidar el plazo al aprobar.
- El cliente puede consultar el estado de sus solicitudes (`consultar_solicitud`, solo lectura, filtrada por cliente).
- Límites conocidos del endpoint de decisión: el token es compartido y el registro no guarda quién decidió; el token
  viaja en una cabecera, así que en producción hace falta HTTPS. Los límites son en memoria y por proceso.
- MCP por `stdio` y de solo lectura. Descartado: `streamable-http`, que expondría datos de pedidos por red y necesitaría
  autenticación propia. No expone `solicitar_cambio_talla`: crear solicitudes se queda en `/chat`, con sus límites de uso.
- El servidor MCP tiene su propia configuración mínima (`ConfigMCP`): no pide ni la clave de la API ni el token.
- Docker: caché del modelo en un volumen, no dentro de la imagen (más ligera y no se reconstruye con cada cambio).
  `requirements.txt` fija rangos a partir de las versiones probadas (la API de `mcp` 2.x difiere de la 1.x).
