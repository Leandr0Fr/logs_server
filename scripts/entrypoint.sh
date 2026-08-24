#!/bin/sh
set -e

# Aplicar migraciones antes de levantar la API
alembic upgrade head

# UVICORN_WORKERS: procesos para escalar CPU (parseo de lotes grandes).
exec uvicorn src.main:app --host 0.0.0.0 --port 8080 --workers "${UVICORN_WORKERS:-1}"
