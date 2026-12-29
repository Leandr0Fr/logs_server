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
    session: AsyncSession,
    user_id: int,
    project_id: int,
    name: str,
    log_schema: list[dict] | None = None,
) -> App:
    """
    Crea una app dentro de un proyecto (requiere OWNER/EDITOR).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        project_id (int): id del proyecto.
        name (str): Nombre de la app.
        log_schema (list[dict] | None): Estructura declarada del payload `data`.
    Returns:
        App: App creada.
    """
    await ensure_project_role(session, user_id, project_id, CAN_EDIT)
    app = App(project_id=project_id, name=name, log_schema=log_schema)
    session.add(app)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Ya existe una app con ese nombre"
        ) from exc
    await session.refresh(app)
    return app


async def update_app(
    session: AsyncSession,
    user_id: int,
    app_id: int,
    name: str | None = None,
    log_schema: list[dict] | None = None,
) -> App:
    """
    Edita nombre y/o estructura de logs de una app (requiere OWNER/EDITOR).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        app_id (int): id de la app.
        name (str | None): Nuevo nombre (si se envía).
        log_schema (list[dict] | None): Nueva estructura (si se envía).
    Returns:
        App: App actualizada.
    """
    app = await get_app_or_404(session, app_id)
    await ensure_project_role(session, user_id, app.project_id, CAN_EDIT)
    if name is not None:
        app.name = name
    if log_schema is not None:
        app.log_schema = log_schema
    session.add(app)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Ya existe una app con ese nombre"
        ) from exc
    await session.refresh(app)
    return app


async def create_instance(
    session: AsyncSession, user_id: int, app_id: int, name: str
) -> AppInstance:
    """
    Crea una instancia/entorno de la app (requiere OWNER/EDITOR).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        app_id (int): id de la app.
        name (str): Nombre del entorno (ej. dev, production).
    Returns:
        AppInstance: Instancia creada.
    """
    app = await get_app_or_404(session, app_id)
    await ensure_project_role(session, user_id, app.project_id, CAN_EDIT)
    instance = AppInstance(app_id=app_id, name=name)
    session.add(instance)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="Ya existe una instancia con ese nombre"
        ) from exc
    await session.refresh(instance)
    return instance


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


async def get_instance_or_404(session: AsyncSession, instance_id: int) -> AppInstance:
    """
    Busca una instancia por id.
    Args:
        session (AsyncSession): Sesión de DB.
        instance_id (int): id de la instancia.
    Returns:
        AppInstance: Instancia encontrada.
    """
    instance = await session.get(AppInstance, instance_id)
    if instance is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Instancia no encontrada")
    return instance


async def create_api_key(
    session: AsyncSession,
    user_id: int,
    instance_id: int,
    description: str | None,
    scope: ApiKeyScope = ApiKeyScope.WRITE,
) -> dict:
    """
    Genera una API key para una instancia (requiere OWNER/EDITOR/WRITER).
    La key en texto plano se devuelve una sola vez.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario creador.
        instance_id (int): id de la instancia (dev, production, ...).
        description (str | None): Descripción opcional.
        scope (ApiKeyScope): Permiso de la key (READ/WRITE/READ_WRITE).
    Returns:
        dict: API key creada, incluye "key" en texto plano.
    """
    instance = await get_instance_or_404(session, instance_id)
    app = await get_app_or_404(session, instance.app_id)
    await ensure_project_role(session, user_id, app.project_id, CAN_WRITE)

    key, prefix, key_hash = new_api_key()
    api_key = ApiKey(
        key_hash=key_hash,
        prefix=prefix,
        description=description,
        scope=scope,
        instance_id=instance_id,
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
        "instance_id": instance.id,
        "instance_name": instance.name,
        "created_at": api_key.created_at,
        "key": key,
    }


async def list_api_keys(
    session: AsyncSession, user_id: int, app_id: int
) -> list[dict]:
    """
    API keys de todas las instancias de una app, sin el secreto
    (cualquier miembro).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        app_id (int): id de la app.
    Returns:
        list[dict]: Keys con el nombre de su instancia.
    """
    app = await get_app_or_404(session, app_id)
    await ensure_project_role(session, user_id, app.project_id)
    result = await session.exec(
        select(ApiKey, AppInstance.name)
        .join(AppInstance, AppInstance.id == ApiKey.instance_id)
        .where(AppInstance.app_id == app_id)
        .order_by(ApiKey.id)
    )
    return [
        {
            "id": key.id,
            "prefix": key.prefix,
            "description": key.description,
            "scope": key.scope,
            "is_active": key.is_active,
            "instance_id": key.instance_id,
            "instance_name": instance_name,
            "created_at": key.created_at,
        }
        for key, instance_name in result.all()
    ]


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
    instance = await get_instance_or_404(session, api_key.instance_id)
    app = await get_app_or_404(session, instance.app_id)
    await ensure_project_role(session, user_id, app.project_id, CAN_EDIT)

    api_key.is_active = False
    session.add(api_key)
    await session.commit()
    await redis_cache.client.delete(APIKEY_CACHE_KEY.format(key_hash=api_key.key_hash))
