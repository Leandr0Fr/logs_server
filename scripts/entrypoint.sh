#!/bin/sh
set -e

# Aplicar migraciones antes de levantar la API
alembic upgrade head

exec uvicorn src.main:app --host 0.0.0.0 --port 8080
