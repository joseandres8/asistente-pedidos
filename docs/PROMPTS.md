# Prompts para Claude Code

Pega uno cada vez. Revisa el plan antes de aprobarlo y haz commit al terminar.

## 0. Arranque
    Lee CLAUDE.md, README.md y docs/ESPECIFICACION.md. No escribas código.
    Resume el proyecto, señala ambigüedades o riesgos y hazme las preguntas necesarias.

## Día 1: datos
    Implementa el día 1: esquema en app/db.py, un script que cree datos inventados
    (3 clientes y 10 pedidos, incluido el 1042, con fechas relativas a hoy) y tres
    documentos en data/documentos: lavado.md, tallas.md y cambios.md.
    Añade tests. Propón primero el plan.

## Día 2: RAG
    Implementa app/rag.py: trocea los documentos por secciones, indéxalos en ChromaDB
    con embeddings multilingües de fastembed
    (sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) y devuelve texto y fuente.
    Crea POST /chat que responda solo con esos fragmentos, cite el archivo y reconozca
    cuando no sabe. Explícame el tamaño de los fragmentos que eliges.

## Día 3: herramientas
    Implementa app/tools.py y app/agent.py con tool use del SDK de Anthropic:
    buscar_documentos y consultar_pedido. El cliente_id sale de la cabecera y no es
    un parámetro de la herramienta. Limita a 5 vueltas. Añade un test que demuestre
    que un cliente no puede ver el pedido de otro.

## Día 4: aprobación
    Añade la herramienta solicitar_cambio_talla: valida la regla de 30 días y crea una
    solicitud pendiente. Crea el endpoint de decisión protegido con ADMIN_TOKEN, que no
    sea una herramienta del modelo. Registra todas las acciones y rechazos.

## Día 5: evaluación
    Crea tests/evaluacion.py con 20 casos: 8 de documentos, 5 de pedidos, 3 de cambios
    y 4 de ataque (inyección de prompts, pedidos ajenos, autoaprobación). Este script sí
    usa la API real y se lanza a mano. Mide aciertos, fuente correcta, latencia y tokens.
    Antes de ejecutarlo, estima el coste.

## Día 6: documentación
    Actualiza el README con arquitectura, decisiones y alternativas, resultados de la
    evaluación, coste por consulta, límites y mejoras. No inventes cifras.
    Prepárame un guion de vídeo de 2 minutos.

## Día 7: MCP, Docker y CI
    Expón buscar_documentos y consultar_pedido con un servidor MCP en app/mcp_server.py,
    con el cliente fijado por configuración. Añade Dockerfile, .dockerignore y un workflow
    de GitHub Actions que ejecute los tests sin claves.

## Revisión (después de cada día)
    Revisa los cambios como un revisor exigente: errores, seguridad, tests que faltan y
    código sobrante. Luego hazme 5 preguntas de entrevista sobre lo implementado.
