"""
Dependencias de autenticación.

- Usuarios: token opaco Bearer, la sesión vive en Redis (logout = borrar la clave).
- Apps: header X-API-Key con scope (READ/WRITE/READ_WRITE), hash en DB y
  cache del lookup en Redis.
"""

import json

from fastapi import Depends, Header, HTTPException, Request, status
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.cache.redis import redis_cache
from src.config.settings import settings
from src.database.models import ApiKey
from src.database.session import get_session
from src.dependencies.rate_limit import check_rate
from src.enums.api_key import READ_SCOPES, WRITE_SCOPES, ApiKeyScope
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


async def resolve_api_key(
    x_api_key: str, session: AsyncSession
) -> tuple[int, ApiKeyScope]:
    """
    Autentica una API key y devuelve (app_id, scope), con cache en Redis.
    Args:
        x_api_key (str): API key en texto plano.
        session (AsyncSession): Sesión de DB.
    Returns:
        tuple[int, ApiKeyScope]: id de la app y scope de la key.
    """
    key_hash = hash_api_key(x_api_key)
    cache_key = APIKEY_CACHE_KEY.format(key_hash=key_hash)

    cached = await redis_cache.client.get(cache_key)
    if cached is not None:
        # "" es el marcador negativo: key inválida/revocada ya consultada.
        if cached == "":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="API key inválida")
        app_id, scope = cached.split(":", 1)
        return int(app_id), ApiKeyScope(scope)

    result = await session.exec(
        select(ApiKey).where(ApiKey.key_hash == key_hash, ApiKey.is_active == True)  # noqa: E712
    )
    api_key = result.first()
    if api_key is None:
        # Cache negativo corto: evita que keys inválidas martillen la DB.
        await redis_cache.client.setex(cache_key, 60, "")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="API key inválida")

    await redis_cache.client.setex(
        cache_key,
        settings.CACHE_TTL_SECONDS,
        f"{api_key.app_id}:{api_key.scope.value}",
    )
    return api_key.app_id, api_key.scope


async def get_ingest_app_id(
    x_api_key: str = Header(..., alias="X-API-Key"),
    session: AsyncSession = Depends(get_session),
) -> int:
    """
    Autentica la ingesta: exige scope de escritura y aplica rate limit por app.
    Args:
        x_api_key (str): API key en texto plano.
        session (AsyncSession): Sesión de DB.
    Returns:
        int: id de la app dueña de la key.
    """
    app_id, scope = await resolve_api_key(x_api_key, session)
    if scope not in WRITE_SCOPES:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail=f"La key tiene scope {scope.value}: no permite escribir logs",
        )
    await check_rate(f"ingest:{app_id}", settings.RATE_LIMIT_INGEST_PER_MIN)
    return app_id


async def get_query_identity(
    request: Request,
    x_api_key: str | None = Header(None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """
    Identidad para consultar logs: sesión de usuario (Bearer) o API key
    con scope de lectura. Aplica rate limit por identidad.
    Args:
        request (Request): Request entrante.
        x_api_key (str | None): API key opcional.
        session (AsyncSession): Sesión de DB.
    Returns:
        dict: {"user_id": int} o {"key_app_id": int}.
    """
    if x_api_key is not None:
        app_id, scope = await resolve_api_key(x_api_key, session)
        if scope not in READ_SCOPES:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail=f"La key tiene scope {scope.value}: no permite leer logs",
            )
        await check_rate(f"query:key:{app_id}", settings.RATE_LIMIT_QUERY_PER_MIN)
        return {"key_app_id": app_id}

    user = await get_current_user(request)
    await check_rate(f"query:user:{user['user_id']}", settings.RATE_LIMIT_QUERY_PER_MIN)
    return {"user_id": user["user_id"]}
