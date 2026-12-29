"""
Módulo principal de la aplicación.
Inicializa la APP, registra las rutas y el lifespan.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.cache.redis import redis_cache
from src.config.settings import settings
from src.database.engine import async_engine
from src.routes import register_routes
from src.utils.version import get_version_sync


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Lifespan: conecta Redis al inicio y libera recursos al apagar."""
    await redis_cache.init()
    yield
    await redis_cache.close()
    await async_engine.dispose()


def create_app() -> FastAPI:
    """
    Crea la aplicación FastAPI y registra las rutas.
    Returns:
        FastAPI: La instancia de la aplicación FastAPI.
    """
    app_fastapi = FastAPI(
        title="logs_system",
        description=(
            "Backend para centralizar logs de múltiples apps e instancias.\n\n"
            "**Flujo típico**: el admin (GOD) crea tu usuario (`POST /users`), "
            "logueate y usá el token como `Authorization: Bearer <token>` → "
            "creá un proyecto → una app (con la estructura de sus logs) → "
            "instancias (dev, production) → una API key por instancia. "
            "La app envía logs con el header `X-API-Key` (`POST /logs`; "
            "sirve también para carga diferida de clientes offline) y los "
            "miembros del proyecto los consultan con filtros en `GET /logs`. "
            "Invitá otros devs con `POST /projects/{id}/members`."
        ),
        version=get_version_sync(),
        debug=settings.DEBUG,
        openapi_url=f"{settings.API_V1_STR}/openapi.json",
        lifespan=lifespan,
    )
    app_fastapi.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_routes(app_fastapi)
    return app_fastapi


app = create_app()
