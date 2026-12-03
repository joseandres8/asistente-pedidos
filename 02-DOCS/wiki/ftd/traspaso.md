---
author: Jose Andres
branch: main
status: handoff
---
# Traspaso: estado del proyecto y siguiente paso

Nota para retomar el trabajo en otra sesión (por ejemplo, en VS Code). Lee antes `CLAUDE.md`, `docs/OBJETIVO.md` y `docs/ESPECIFICACION.md`, y las notas por día de esta carpeta.

## Estado
- `main` contiene los días 1 a 7 (PR #1 a #4 fusionados). Último merge: `4421390`.
- `python -m pytest`: 331 passed en Python 3.13 y 3.14. Ningún test llama a la API real.
- CI en GitHub Actions: los 3 jobs (Tests 3.13, Tests 3.14, Imagen de Docker) en verde sobre `main`.
- Docker verificado en local (build, arranque en ~15 s, `HEALTHCHECK`, reinicio con datos). MCP verificado con el cliente MCP del SDK (en memoria, por `stdio` y desde la imagen).

## Qué NO está verificado
- **Ninguna conversación real con Claude.** `/chat` solo se ha visto llegar hasta la API con una clave falsa (401 → 502). No hay resultados reales de aciertos, latencia ni coste.
- El servidor MCP con Claude Desktop.
- El umbral `UMBRAL_DISTANCIA = 0.76`: no separa limpio. Con el modelo real y 26 preguntas, las 15 con respuesta quedan entre 0.250 y 0.630 (top1 correcto en 12 de 15), pero 5 de las 11 sin relación también quedan dentro (por ejemplo "horario de atención" a 0.526). La segunda barrera es el prompt, y está sin medir.

## Qué falta, en orden
1. **Ejecutar la evaluación con la API real** (día 5). Ver abajo.
2. **Decidir el umbral y el prompt** según los resultados (los casos D6-D8 son preguntas sin respuesta en los documentos, pensados para medir si el modelo dice "no lo sé").
3. **Día 6:** README final con arquitectura, decisiones y alternativas, resultados de la evaluación, coste por consulta, límites y mejoras, más un guion de vídeo de 2 minutos. Sin inventar cifras.
4. Probar el servidor MCP con Claude Desktop (configuración en el README).
5. Borrar las ramas ya fusionadas desde GitHub: `dia-1-datos`, `dia-2-rag`, `dia-3-herramientas`, `dia-4-aprobacion`, `dia-5-evaluacion`, `dia-7-mcp-docker-ci`.

## Cómo ejecutar la evaluación
En `.env` (no va a Git): `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL=claude-haiku-5-5` y un `ADMIN_TOKEN` de al menos 32 caracteres.

    python -m tests.evaluacion --estimar                  # sin llamar a la API
    python -m tests.evaluacion --ejecutar --max-usd 0.50  # pide confirmación y se corta al llegar al tope

La estimación para Haiku 5.5 es de 0,0055 a 0,088 USD por tanda de 20 casos (supuestos, no mediciones; el máximo es un techo). Guarda `docs/evaluacion-resultados.json` y `.md`. Los comprobadores son deterministas: un fallo puede ser una respuesta correcta redactada de otra forma, así que hay que leer los fallos antes de concluir nada. Con los resultados reales, actualizar el README y las notas del día 5.

## Reglas de trabajo (de `CLAUDE.md`, resumidas)
- Primero un plan y esperar aprobación. Cambios pequeños, un día cada vez, un commit por paso.
- Cada función nueva lleva su test; los tests no llaman a la API real.
- Nunca leer ni mostrar `.env`, ni pegar claves en el chat o en el código.
- Los permisos se comprueban en el código, no solo en el prompt. El `cliente_id` viene de la sesión. El modelo no puede aprobar cambios.

## Cosas que se aprendieron y conviene recordar
- `mcp` 2.x: `FastMCP` pasó a `MCPServer` (`from mcp.server.mcpserver import MCPServer`). `requirements.txt` fija rangos.
- El razonamiento de los modelos 5.5 cuenta dentro de `max_tokens` (ahora 4096).
- `ADMIN_TOKEN` es obligatorio y de al menos 32 caracteres: sin él la app no arranca.
- Límites de uso en memoria y por proceso (peticiones por minuto, tokens por día, fallos del token). Configurables con `LIMITE_*`. Se pierden al reiniciar.
- En Docker, el usuario necesita un directorio personal real y `HF_HOME` dentro del volumen: con `/nonexistent` el modelo no se descargaba.
- Límites conocidos: token de administración compartido (el registro no guarda quién decidió), en producción hace falta HTTPS, y el plazo de 30 días se comprueba al pedir el cambio, no al aprobarlo.
