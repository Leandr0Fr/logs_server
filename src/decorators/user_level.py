"""Autorización por rol de plataforma.

Uso::

    @router.post("/projects")
    async def create(user: dict = Depends(require_level(PlatformRole.DEV))):
        ...
"""

from collections.abc import Callable
from typing import Any

from fastapi import Depends, HTTPException, status

from src.dependencies.auth import get_current_user
from src.enums.role import PlatformRole


def require_level(*allowed_roles: PlatformRole) -> Callable:
    """
    Dependencia que exige alguno de los roles de plataforma indicados.
    Args:
        *allowed_roles (PlatformRole): Roles permitidos.
    Returns:
        Callable: Dependencia FastAPI que devuelve el payload de sesión.
    """
    allowed = {role.value for role in allowed_roles}

    async def dependency(user: dict[str, Any] = Depends(get_current_user)) -> dict:
        if not allowed & set(user.get("roles", [])):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail=f"Se requiere rol: {', '.join(sorted(allowed))}",
            )
        return user

    return dependency
