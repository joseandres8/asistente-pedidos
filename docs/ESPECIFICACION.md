# Especificación

## Objetivo
Responder dudas de clientes, consultar pedidos y preparar cambios de talla con aprobación humana.

## Casos
1. "¿Cómo lavo el maillot?" -> responde con los documentos y cita el archivo.
2. "¿Dónde está mi pedido 1042?" -> consulta la base de datos.
3. "Quiero cambiar la talla" -> comprueba la política y crea una solicitud `pendiente`.
4. Una persona aprueba o rechaza la solicitud.
5. Intentos de ver pedidos ajenos o saltarse reglas -> se rechazan y se registran.

## Estructura
    app/main.py      API FastAPI
    app/config.py    variables de entorno
    app/db.py        acceso a SQLite
    app/rag.py       indexar y buscar documentos
    app/tools.py     herramientas del modelo
    app/agent.py     bucle de tool use
    app/mcp_server.py  (día 7)
    data/documentos/ lavado.md, tallas.md, cambios.md
    tests/

## Datos
- clientes(id, nombre)
- pedidos(id, cliente_id, producto, talla, estado, fecha_entrega)
- solicitudes(id, pedido_id, talla_nueva, estado, creada_en)
- registro(id, fecha, cliente_id, accion, detalle)

## API
- POST /chat  cabecera X-Cliente-Id; cuerpo {"mensaje": "..."}; respuesta {"respuesta", "fuentes"}
- POST /solicitudes/{id}/decision  cabecera X-Admin-Token; cuerpo {"aprobar": true}

X-Cliente-Id simula un usuario autenticado. No es autenticación real: indícalo en el README.

## Reglas
- Si los documentos no contienen la respuesta, lo dice.
- Cambios solo de pedidos entregados hace 30 días o menos.
- Máximo 5 vueltas del bucle de herramientas por mensaje.

## Terminado cuando
- Los 5 casos funcionan y tienen test.
- 20 preguntas evaluadas, con resultados en el README.
