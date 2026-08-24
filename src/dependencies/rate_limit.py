"""
Rate limiting con Redis: contador por ventana fija de 60s.
"""

import time

from fastapi import HTTPException, status

from src.cache.redis import redis_cache

WINDOW_SECONDS = 60


async def check_rate(bucket: str, limit: int) -> None:
    """
    Cuenta una request en el bucket y corta con 429 si superó el límite.
    Args:
        bucket (str): Identidad a limitar (ej. "auth:1.2.3.4", "ingest:7").
        limit (int): Máximo de requests por ventana de 60s.
    Returns:
        None
    """
    window = int(time.time() // WINDOW_SECONDS)
    key = f"rl:{bucket}:{window}"
    count = await redis_cache.client.incr(key)
    if count == 1:
        await redis_cache.client.expire(key, WINDOW_SECONDS)
    if count > limit:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Demasiadas requests (límite {limit}/min), reintentá en un rato",
        )
