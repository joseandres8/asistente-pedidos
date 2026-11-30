# Asistente de pedidos (demo personal)

Asistente de atención al cliente para **Rampa**, una tienda ficticia de ropa ciclista.
Datos y documentos inventados.

## Empezar

1. Instala Python 3.12, Git, VS Code y Claude Code.
2. Abre esta carpeta en VS Code (Archivo > Abrir carpeta).
3. En el terminal integrado:

Windows (PowerShell):

    py -3.12 -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env

Linux / macOS:

    python3.12 -m venv .venv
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
- [ ] Día 1: datos y documentos
- [ ] Día 2: RAG con citas
- [ ] Día 3: consulta de pedidos
- [ ] Día 4: cambio de talla con aprobación
- [ ] Día 5: evaluación y seguridad
- [ ] Día 6: README y vídeo
- [ ] Día 7: MCP, Docker y CI

## Decisiones
- SQLite por simplicidad en la demo.
