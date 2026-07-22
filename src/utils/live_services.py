"""
Módulo para verificar los servicios de la aplicación.
"""

from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from src.cache.redis import redis_cache
from src.database.engine import async_engine


async def is_database_alive() -> bool:
    """
    Comprueba que Postgres responde.
    Returns:
        bool: True si la conexión está viva.
    """
    try:
        async with async_engine.connect() as conn:
            return await conn.run_sync(
                lambda sync_conn: sync_conn.dialect.do_ping(sync_conn.connection.dbapi_connection)
            )
    except (SQLAlchemyError, OSError):
        return False


async def is_redis_alive() -> bool:
    """
    Comprueba que Redis responde.
    Returns:
        bool: True si la conexión está viva.
    """
    try:
        return await redis_cache.client.ping()
    except (RedisError, RuntimeError, OSError):
        return False


async def check_live_services() -> dict[str, bool]:
    """
    Estado de los servicios externos de la app.
    Returns:
        dict[str, bool]: Flags de disponibilidad por servicio.
    """
    return {
        "database": await is_database_alive(),
        "redis": await is_redis_alive(),
    }
