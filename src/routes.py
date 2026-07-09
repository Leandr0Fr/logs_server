"""
Registra las rutas de la API.
"""

from fastapi import FastAPI

from src.config.settings import settings
from src.controller.health import router as health_router


def register_routes(app: FastAPI) -> None:
    """
    Agrega las rutas a la aplicación.
    Args:
        app (FastAPI): La instancia de la aplicación FastAPI.
    Returns:
        None
    """
    app.include_router(health_router, prefix=settings.API_V1_STR)
