# Imagen de la API (y del servidor MCP: cambia el comando). Sin secretos dentro: se pasan al ejecutar.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RAMPA_DB=/datos/rampa.db \
    RAMPA_CHROMA=/datos/chroma \
    FASTEMBED_CACHE_PATH=/datos/fastembed \
    HF_HOME=/datos/huggingface

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY data/documentos ./data/documentos

# Usuario sin privilegios; /datos es el volumen con la base, el índice y el modelo de embeddings (unos 235 MB).
# Con directorio personal real: Hugging Face y otras librerías escriben en ~/.cache y fallan si no existe.
RUN useradd --system --uid 10001 --create-home rampa \
    && mkdir /datos && chown rampa /datos
USER rampa
VOLUME /datos
EXPOSE 8000

# El primer arranque indexa y puede descargar el modelo: de ahí el periodo de gracia largo.
HEALTHCHECK --interval=30s --timeout=5s --start-period=300s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=3)"]

# Un solo proceso: los límites de uso están en memoria y no se compartirían entre varios.
CMD ["sh", "-c", "python -m app.datos_demo --si-falta && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
