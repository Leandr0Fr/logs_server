"""
Servicio de logs: ingesta masiva por API key y consulta con filtros.
"""

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.cache.redis import redis_cache
from src.config.settings import settings
from src.database.models import App, AppInstance, Log
from src.enums.log import LogType
from src.schemas.log import IngestIn
from src.services.project.project import ensure_project_role

INSTANCE_CACHE_KEY = "inst:{app_id}:{name}"

MAX_PAGE_SIZE = 1000


async def resolve_instance_id(session: AsyncSession, app_id: int, name: str) -> int:
    """
    Devuelve el id de la instancia, creándola si no existe (race-safe).
    Cachea el resultado en Redis.
    Args:
        session (AsyncSession): Sesión de DB.
        app_id (int): id de la app dueña.
        name (str): Nombre de la instancia.
    Returns:
        int: id de la instancia.
    """
    cache_key = INSTANCE_CACHE_KEY.format(app_id=app_id, name=name)
    cached = await redis_cache.client.get(cache_key)
    if cached is not None:
        return int(cached)

    lookup = select(AppInstance.id).where(
        AppInstance.app_id == app_id, AppInstance.name == name
    )
    instance_id = (await session.exec(lookup)).first()
    if instance_id is None:
        await session.execute(
            pg_insert(AppInstance)
            .values(app_id=app_id, name=name)
            .on_conflict_do_nothing()
        )
        # Commit inmediato: el id no puede llegar al cache (ni usarse desde
        # otro worker) antes de que la fila exista para todos. Sin esto, otro
        # proceso insertaba logs contra una instancia aún no commiteada → FK error.
        await session.commit()
        instance_id = (await session.exec(lookup)).first()

    await redis_cache.client.setex(cache_key, settings.CACHE_TTL_SECONDS, instance_id)
    return instance_id


async def ingest_batches(
    session: AsyncSession, app_id: int, batches: list[IngestIn]
) -> int:
    """
    Inserta varios grupos instancia+logs en un solo INSERT masivo.
    Pensado también para cargas diferidas (clientes offline): cada log
    lleva su occurred_at real y created_at marca la recepción.
    Args:
        session (AsyncSession): Sesión de DB.
        app_id (int): id de la app autenticada por API key.
        batches (list[IngestIn]): Grupos de instancia + logs.
    Returns:
        int: Cantidad de logs insertados.
    """
    now = datetime.now()
    instance_ids: dict[str, int] = {}
    rows = []
    for batch in batches:
        if batch.instance not in instance_ids:
            instance_ids[batch.instance] = await resolve_instance_id(
                session, app_id, batch.instance
            )
        rows.extend(
            {
                "type": log.type,
                "message": log.message,
                "consumer": log.consumer,
                "data": log.data,
                "occurred_at": log.occurred_at,
                "instance_id": instance_ids[batch.instance],
                "created_at": now,
            }
            for log in batch.logs
        )
    await session.execute(insert(Log), rows)
    await session.commit()
    return len(rows)


async def ingest_logs(session: AsyncSession, app_id: int, payload: IngestIn) -> int:
    """
    Inserta un lote de logs de una sola instancia.
    Args:
        session (AsyncSession): Sesión de DB.
        app_id (int): id de la app autenticada por API key.
        payload (IngestIn): Instancia + lote de logs.
    Returns:
        int: Cantidad de logs insertados.
    """
    return await ingest_batches(session, app_id, [payload])


def build_log_query(
    app_id: int,
    instance: str | None = None,
    log_type: LogType | None = None,
    consumer: str | None = None,
    data: dict | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    before_id: int | None = None,
    limit: int = 100,
):
    """
    Arma el SELECT de logs con los filtros pedidos (paginación por cursor).
    Args:
        app_id (int): id de la app.
        instance (str | None): Nombre de instancia.
        log_type (LogType | None): Tipo de log.
        consumer (str | None): Identificador del consumidor (ej. CUIT).
        data (dict | None): Filtro de contención JSONB (data @> {...}).
        from_date (datetime | None): Desde (created_at).
        to_date (datetime | None): Hasta (created_at).
        before_id (int | None): Cursor: solo logs con id menor.
        limit (int): Tamaño de página.
    Returns:
        Select: Query lista para ejecutar.
    """
    stmt = (
        select(Log, AppInstance.name)
        .join(AppInstance, AppInstance.id == Log.instance_id)
        .where(AppInstance.app_id == app_id)
    )
    if instance is not None:
        stmt = stmt.where(AppInstance.name == instance)
    if log_type is not None:
        stmt = stmt.where(Log.type == log_type)
    if consumer is not None:
        stmt = stmt.where(Log.consumer == consumer)
    if data:
        stmt = stmt.where(Log.data.contains(data))
    if from_date is not None:
        stmt = stmt.where(Log.created_at >= from_date)
    if to_date is not None:
        stmt = stmt.where(Log.created_at <= to_date)
    if before_id is not None:
        stmt = stmt.where(Log.id < before_id)
    return stmt.order_by(Log.id.desc()).limit(min(limit, MAX_PAGE_SIZE))


async def query_logs(
    session: AsyncSession, user_id: int | None, app_id: int, **filters
) -> dict:
    """
    Consulta logs de una app.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int | None): id del usuario (exige membresía en el proyecto);
            None cuando ya autorizó una API key de lectura de esa app.
        app_id (int): id de la app.
        **filters: Filtros de build_log_query.
    Returns:
        dict: Página de logs y cursor siguiente.
    """
    app = await session.get(App, app_id)
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="App no encontrada")
    if user_id is not None:
        await ensure_project_role(session, user_id, app.project_id)

    rows = (await session.exec(build_log_query(app_id, **filters))).all()
    items = [
        {
            "id": log.id,
            "instance": instance_name,
            "type": log.type,
            "message": log.message,
            "consumer": log.consumer,
            "data": log.data,
            "occurred_at": log.occurred_at,
            "created_at": log.created_at,
        }
        for log, instance_name in rows
    ]
    limit = min(filters.get("limit", 100), MAX_PAGE_SIZE)
    next_before_id = items[-1]["id"] if len(items) == limit else None
    return {"items": items, "next_before_id": next_before_id}
