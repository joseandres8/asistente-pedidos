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
- [ ] Día 5: evaluación y seguridad
- [ ] Día 6: README y vídeo
- [ ] Día 7: MCP, Docker y CI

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

**Aviso:** `X-Cliente-Id` simula un usuario autenticado. No es autenticación real:
cualquiera que conozca un id puede usarlo.

## Decisiones
- SQLite por simplicidad en la demo.
- RAG: un fragmento por sección `##`. Descartado: trozos de tamaño fijo, porque cortan frases y empeoran la cita.
- `UMBRAL_DISTANCIA = 0.76` es un filtro grueso, no una frontera limpia. Medido con el modelo real y 26 preguntas
  (15 con respuesta, 11 sin relación): las preguntas con respuesta quedan entre 0.250 y 0.630, pero 5 de las 11 sin
  relación también quedan dentro de 0.76 (las cercanas al dominio, como "horario de atención" a 0.526 o
  "reclamación de un pedido" a 0.466). Ningún umbral único las separa. La segunda barrera es el prompt: el modelo debe
  decir que no lo sabe si los fragmentos no responden. Eso se medirá con la API real en el día 5.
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
- Límites conocidos: sin límite de intentos para el token ni de peticiones por cliente (día 5).
- El plazo de 30 días se comprueba **al pedir** el cambio, no al aprobarlo: la demora de la revisión no es culpa del cliente.
  La persona que aprueba siempre puede rechazar. Descartado: revalidar el plazo al aprobar.
- El cliente puede consultar el estado de sus solicitudes (`consultar_solicitud`, solo lectura, filtrada por cliente).
- Límites conocidos del endpoint de decisión: el token es compartido y el registro no guarda quién decidió; el token
  viaja en una cabecera, así que en producción hace falta HTTPS; sin límite de intentos (día 5).
