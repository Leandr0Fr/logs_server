"""
Dependencias de autenticación.

- Usuarios: token opaco Bearer, la sesión vive en Redis (logout = borrar la clave).
- Apps: header X-API-Key, hash en DB y cache del lookup en Redis.
"""

import json

from fastapi import Depends, Header, HTTPException, Request, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.cache.redis import redis_cache
from src.config.settings import settings
from src.database.models import ApiKey
from src.database.session import get_session
from src.utils.security import hash_api_key

SESSION_KEY = "session:{token}"
APIKEY_CACHE_KEY = "apikey:{key_hash}"


def get_bearer_token(request: Request) -> str:
    """
    Extrae el token Bearer del header Authorization.
    Args:
        request (Request): Request entrante.
    Returns:
        str: Token opaco.
    """
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="No autenticado")
    return auth.removeprefix("Bearer ").strip()


async def get_current_user(request: Request) -> dict:
    """
    Resuelve la sesión del usuario desde Redis.
    Args:
        request (Request): Request entrante.
    Returns:
        dict: Payload de sesión {"user_id", "username", "roles"}.
    """
    token = get_bearer_token(request)
    raw = await redis_cache.client.get(SESSION_KEY.format(token=token))
    if raw is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="Sesión inválida o expirada"
        )
    return json.loads(raw)


async def get_ingest_app_id(
    x_api_key: str = Header(..., alias="X-API-Key"),
    session: AsyncSession = Depends(get_session),
) -> int:
    """
    Autentica una app por API key y devuelve su app_id.
    Cachea el resultado en Redis para no golpear la DB en cada log.
    Args:
        x_api_key (str): API key en texto plano.
        session (AsyncSession): Sesión de DB.
    Returns:
        int: id de la app dueña de la key.
    """
    key_hash = hash_api_key(x_api_key)
    cache_key = APIKEY_CACHE_KEY.format(key_hash=key_hash)

    cached = await redis_cache.client.get(cache_key)
    if cached is not None:
        # "" es el marcador negativo: key inválida/revocada ya consultada.
        if cached == "":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="API key inválida")
        return int(cached)

    result = await session.exec(
        select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active == True)  # noqa: E712
    )
    api_key = result.first()
    if api_key is None:
        # Cache negativo corto: evita que keys inválidas martillen la DB.
        await redis_cache.client.setex(cache_key, 60, "")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="API key inválida")

    await redis_cache.client.setex(
        cache_key, settings.CACHE_TTL_SECONDS, api_key.app_id
    )
    return api_key.app_id
