# Imagen de la aplicacion web de VetVision AI (app/), solo inferencia en CPU con ONNX Runtime.
# Los modelos (.onnx y .onnx.data) NO van dentro de la imagen: estan fuera de git y se montan
# como volumen de solo lectura en /srv/vetvision/models (ver docker-compose.yml).
# Los datos (base SQLite e imagenes de estudios) viven en el volumen /datos.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    VETVISION_HOST=0.0.0.0 \
    VETVISION_PORT=8000 \
    VETVISION_DIR_DATOS=/datos

# libgomp1: lo necesita ONNX Runtime. Sin curl: el chequeo de salud usa Python.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/vetvision

COPY requirements-app.txt .
RUN pip install -r requirements-app.txt

# Solo lo que la app usa en ejecucion (ver .dockerignore): app/, los dos modulos de src/ que importa
# y el script de lectura de PNG de 16 bits que usa src/imagen_comun.
COPY app ./app
COPY src/__init__.py src/preprocessing.py src/imagen_comun.py ./src/
COPY scripts/unne_alta_calidad.py ./scripts/

RUN useradd --system --create-home vetvision \
    && mkdir -p /datos models \
    && chown -R vetvision:vetvision /datos /srv/vetvision
USER vetvision

VOLUME ["/datos"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/salud', timeout=4).status == 200 else 1)"

CMD ["python", "-m", "app"]
