# Propósito : construye la imagen de la API ITSM simulada.
# Entradas  : api_itsm/ y pyproject.toml del repo; el contexto de build es la raíz del repo.
# Salidas   : una imagen que sirve la API en el puerto 8000 con un usuario sin privilegios.
# Ejecución : `docker compose build api`; el CSV llega por el volumen de docker-compose.yml.

# Imagen fijada por versión de Python y de Debian: actualizarla es un cambio explícito.
FROM python:3.13.18-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Las dependencias van antes que el código: un cambio en api_itsm/ reutiliza esta capa.
COPY pyproject.toml ./
RUN pip install --group ejecucion

COPY api_itsm ./api_itsm

RUN useradd --create-home --uid 10001 api
USER api

EXPOSE 8000

# /salud no pide clave: el chequeo no necesita conocer API_ITSM_KEY.
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=6 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=4)"]

CMD ["uvicorn", "api_itsm.aplicacion:crear_aplicacion_desde_entorno", "--factory", "--host", "0.0.0.0", "--port", "8000"]
