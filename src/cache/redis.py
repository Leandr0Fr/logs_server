"""
Cliente async de Redis.
"""

from collections.abc import AsyncGenerator

import redis.asyncio as redis

from src.config.settings import settings


class RedisCache:
    """Cliente Redis compartido (pool interno de redis-py)."""

    def __init__(self) -> None:
        self._client: redis.Redis | None = None

    @property
    def client(self) -> redis.Redis:
        """
        Cliente Redis (pool interno de redis).
        """
        if self._client is None:
            raise RuntimeError("Redis no inicializado")
        return self._client

    async def init(self) -> redis.Redis:
        """Crea el cliente y verifica que el servidor responda."""
        self._client = redis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
        )
        await self._client.ping()
        return self._client

    async def close(self) -> None:
        """Cierra el cliente y libera conexiones del pool."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None


redis_cache = RedisCache()


async def get_redis() -> AsyncGenerator[redis.Redis, None]:
    """
    Dependencia FastAPI para inyectar el cliente Redis.
    Yields:
        redis.Redis: Cliente async compartido.
    """
    yield redis_cache.client
