"""
Registra las rutas de la API.
"""

from fastapi import FastAPI

from src.config.settings import settings
from src.controller.app import router as app_router
from src.controller.auth import router as auth_router
from src.controller.health import router as health_router
from src.controller.log import router as log_router
from src.controller.project import router as project_router


def register_routes(app: FastAPI) -> None:
    """
    Agrega las rutas a la aplicación.
    Args:
        app (FastAPI): La instancia de la aplicación FastAPI.
    Returns:
        None
    """
    for router in (health_router, auth_router, project_router, app_router, log_router):
        app.include_router(router, prefix=settings.API_V1_STR)
