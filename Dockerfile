FROM python:3.12-slim

WORKDIR /src

# Dependencias del sistema para compilar paquetes Python (p. ej. asyncpg)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Dependencias Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código de la aplicación, migraciones y versión
COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini .
COPY version .
COPY scripts/entrypoint.sh /entrypoint.sh

# Normalizar finales de línea (CRLF en Windows) y permisos de ejecución
RUN sed -i 's/\r$//' /entrypoint.sh \
    && chmod +x /entrypoint.sh \
    && mkdir -p logs

EXPOSE 8080

ENTRYPOINT ["/entrypoint.sh"]
