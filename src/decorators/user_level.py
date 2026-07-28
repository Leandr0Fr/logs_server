"""Decorador de autorización por rol del usuario.

Uso::

    @router.get("/admin")
    @require_level(PlatformRole.GOD)
    async def admin(request: Request):
        ...
"""

from collections.abc import Callable
from functools import wraps
from typing import Any

from fastapi import HTTPException, Request, status

from src.cache.redis import redis_cache
from src.enums.role import PlatformRole


def require_level(*allowed_roles: PlatformRole) -> Callable:
    """Exige que el `role` del JWT coincida con alguno de los roles indicados."""
    allowed = {role.value for role in allowed_roles}

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            request = kwargs.get("request") or next(
                (a for a in args if isinstance(a, Request)), None
            )
            if request is None:
                raise RuntimeError("El endpoint debe declarar request: Request")

            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="No autenticado")

            token = auth.removeprefix("Bearer ").strip()
            payload = await _decode_access_token(token)

            if await redis_cache.client.get(f"blacklist:{token}"):
                raise HTTPException(
                    status.HTTP_401_UNAUTHORIZED, detail="Token invalidado (logout)"
                )

            if payload.get("role") not in allowed:
                raise HTTPException(
                    status.HTTP_403_FORBIDDEN,
                    detail=f"Se requiere rol: {', '.join(sorted(allowed))}",
                )

            return await func(*args, **kwargs)

        return wrapper

    return decorator


async def _decode_access_token(_token: str) -> dict[str, Any]:
    """Placeholder hasta el módulo de auth. El JWT debe traer `role`."""
    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail="Autenticación JWT pendiente de implementar",
    )
