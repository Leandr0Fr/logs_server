"""
Modulo de configuración con Pydantic.
"""

import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

from src.constants.path import LOG_FILE

# Crear el directorio 'logs' si no existe
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

# Configuración logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8")],
)

# Se genera el logger para que tome la configuración
logger = logging.getLogger(__name__)

# Configurar logger de SQLAlchemy para evitar ruido
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)


class Settings(BaseSettings):
    """Clase de configuración para la aplicación FastAPI.

    Define todas las variables de entorno necesarias para la aplicación,
    cargándolas desde el archivo .env (si existe) y proporcionando validación
    a través de Pydantic BaseSettings.
    """

    DATABASE_URL: str

    POSTGRES_USER: str | None = None
    POSTGRES_PASSWORD: str | None = None

    REDIS_URL: str

    # Configuración de CORS
    BACKEND_CORS_ORIGINS: list[str] = ["*"]

    API_V1_STR: str = "/api/v1"

    DEBUG: bool = False

    # Credenciales del admin de plataforma (rol GOD). Se siembra al arrancar
    # (python -m src.seed) si el usuario no existe. Sin registro público:
    # el GOD crea a los devs desde la UI (POST /users).
    GOD_USERNAME: str | None = None
    GOD_PASSWORD: str | None = None

    # TTL de la sesión de usuario en Redis (segundos)
    TOKEN_TTL_SECONDS: int = 60 * 60 * 24
    # TTL del cache de API keys / instancias en Redis (segundos)
    CACHE_TTL_SECONDS: int = 300

    # Rate limits (requests por minuto)
    RATE_LIMIT_AUTH_PER_MIN: int = 20  # login, por IP
    RATE_LIMIT_INGEST_PER_MIN: int = 6000  # POST /logs, por instancia
    RATE_LIMIT_QUERY_PER_MIN: int = 120  # GET /logs, por usuario o key

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
        extra="allow",
    )


settings = Settings()  # type: ignore
