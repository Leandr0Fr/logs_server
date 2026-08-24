"""
Servicio de apps: alta, instancias y API keys.
"""

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.cache.redis import redis_cache
from src.database.models import ApiKey, App, AppInstance
from src.dependencies.auth import APIKEY_CACHE_KEY
from src.enums.api_key import ApiKeyScope
from src.services.project.project import CAN_EDIT, CAN_WRITE, ensure_project_role
from src.utils.security import new_api_key


async def get_app_or_404(session: AsyncSession, app_id: int) -> App:
    """
    Busca una app por id.
    Args:
        session (AsyncSession): Sesión de DB.
        app_id (int): id de la app.
    Returns:
        App: App encontrada.
    """
    app = await session.get(App, app_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="App no encontrada")
    return app


async def create_app(
    session: AsyncSession, user_id: int, project_id: int, name: str
) -> App:
    """
    Crea una app dentro de un proyecto (requiere OWNER/EDITOR).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        project_id (int): id del proyecto.
        name (str): Nombre de la app.
    Returns:
        App: App creada.
    """
    await ensure_project_role(session, user_id, project_id, CAN_EDIT)
    app = App(project_id=project_id, name=name)
    session.add(app)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Ya existe una app con ese nombre"
        ) from exc
    await session.refresh(app)
    return app


async def list_apps(
    session: AsyncSession, user_id: int, project_id: int
) -> list[App]:
    """
    Apps de un proyecto (cualquier miembro).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        project_id (int): id del proyecto.
    Returns:
        list[App]: Apps del proyecto.
    """
    await ensure_project_role(session, user_id, project_id)
    result = await session.exec(select(App).where(App.project_id == project_id))
    return list(result.all())


async def list_instances(
    session: AsyncSession, user_id: int, app_id: int
) -> list[AppInstance]:
    """
    Instancias de una app (cualquier miembro del proyecto).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        app_id (int): id de la app.
    Returns:
        list[AppInstance]: Instancias.
    """
    app = await get_app_or_404(session, app_id)
    await ensure_project_role(session, user_id, app.project_id)
    result = await session.exec(
        select(AppInstance).where(AppInstance.app_id == app_id)
    )
    return list(result.all())


async def create_api_key(
    session: AsyncSession,
    user_id: int,
    app_id: int,
    description: str | None,
    scope: ApiKeyScope = ApiKeyScope.WRITE,
) -> dict:
    """
    Genera una API key para una app (requiere OWNER/EDITOR/WRITER).
    La key en texto plano se devuelve una sola vez.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario creador.
        app_id (int): id de la app.
        description (str | None): Descripción opcional.
        scope (ApiKeyScope): Permiso de la key (READ/WRITE/READ_WRITE).
    Returns:
        dict: API key creada, incluye "key" en texto plano.
    """
    app = await get_app_or_404(session, app_id)
    await ensure_project_role(session, user_id, app.project_id, CAN_WRITE)

    key, prefix, key_hash = new_api_key()
    api_key = ApiKey(
        key_hash=key_hash,
        prefix=prefix,
        description=description,
        scope=scope,
        app_id=app_id,
        user_id=user_id,
    )
    session.add(api_key)
    await session.commit()
    await session.refresh(api_key)
    return {
        "id": api_key.id,
        "prefix": api_key.prefix,
        "description": api_key.description,
        "scope": api_key.scope,
        "is_active": api_key.is_active,
        "created_at": api_key.created_at,
        "key": key,
    }


async def list_api_keys(
    session: AsyncSession, user_id: int, app_id: int
) -> list[ApiKey]:
    """
    API keys de una app, sin el secreto (cualquier miembro).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        app_id (int): id de la app.
    Returns:
        list[ApiKey]: Keys de la app.
    """
    app = await get_app_or_404(session, app_id)
    await ensure_project_role(session, user_id, app.project_id)
    result = await session.exec(select(ApiKey).where(ApiKey.app_id == app_id))
    return list(result.all())


async def revoke_api_key(session: AsyncSession, user_id: int, key_id: int) -> None:
    """
    Revoca una API key (requiere OWNER/EDITOR) e invalida su cache.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        key_id (int): id de la key.
    Returns:
        None
    """
    api_key = await session.get(ApiKey, key_id)
    if api_key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="API key no encontrada")
    app = await get_app_or_404(session, api_key.app_id)
    await ensure_project_role(session, user_id, app.project_id, CAN_EDIT)

    api_key.is_active = False
    session.add(api_key)
    await session.commit()
    await redis_cache.client.delete(APIKEY_CACHE_KEY.format(key_hash=api_key.key_hash))
