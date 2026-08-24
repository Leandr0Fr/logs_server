"""
Servicio de autenticación: registro de devs, login y logout.
Las sesiones son tokens opacos guardados en Redis.
"""

import json

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.cache.redis import redis_cache
from src.config.settings import settings
from src.database.models import Credential, Role, User, UserRole
from src.dependencies.auth import SESSION_KEY
from src.enums.role import PlatformRole
from src.utils.security import hash_password, new_session_token, verify_password


async def register(session: AsyncSession, username: str, password: str) -> User:
    """
    Registra un dev nuevo con rol DEV.
    Args:
        session (AsyncSession): Sesión de DB.
        username (str): Nombre de usuario único.
        password (str): Password en texto plano.
    Returns:
        User: Usuario creado.
    """
    result = await session.exec(select(Role).where(Role.name == PlatformRole.DEV.value))
    dev_role = result.first()
    if dev_role is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Rol DEV no inicializado"
        )

    user = User(username=username)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="El username ya existe"
        ) from exc

    session.add(Credential(user_id=user.id, hashed_password=hash_password(password)))
    session.add(UserRole(user_id=user.id, role_id=dev_role.id))
    await session.commit()
    await session.refresh(user)
    return user


async def get_user_roles(session: AsyncSession, user_id: int) -> list[str]:
    """
    Roles de plataforma de un usuario.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
    Returns:
        list[str]: Nombres de rol.
    """
    result = await session.exec(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id).where(
            UserRole.user_id == user_id
        )
    )
    return list(result.all())


async def login(session: AsyncSession, username: str, password: str) -> str:
    """
    Valida credenciales y crea una sesión en Redis.
    Args:
        session (AsyncSession): Sesión de DB.
        username (str): Nombre de usuario.
        password (str): Password en texto plano.
    Returns:
        str: Token de sesión.
    """
    result = await session.exec(
        select(User, Credential)
        .join(Credential, Credential.user_id == User.id)
        .where(User.username == username, User.is_active == True)  # noqa: E712
    )
    row = result.first()
    if row is None or not verify_password(password, row[1].hashed_password):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas"
        )

    user = row[0]
    token = new_session_token()
    payload = {
        "user_id": user.id,
        "username": user.username,
        "roles": await get_user_roles(session, user.id),
    }
    await redis_cache.client.setex(
        SESSION_KEY.format(token=token),
        settings.TOKEN_TTL_SECONDS,
        json.dumps(payload),
    )
    return token


async def logout(token: str) -> None:
    """
    Invalida la sesión borrándola de Redis.
    Args:
        token (str): Token de sesión.
    Returns:
        None
    """
    await redis_cache.client.delete(SESSION_KEY.format(token=token))
