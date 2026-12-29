"""
Servicio de logs: ingesta masiva por API key y consulta con filtros.
"""

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.models import App, AppInstance, Log
from src.enums.log import LogType
from src.schemas.log import LogIn
from src.services.project.project import ensure_project_role

MAX_PAGE_SIZE = 1000


async def ingest_logs(
    session: AsyncSession, instance_id: int, logs: list[LogIn]
) -> int:
    """
    Inserta un lote de logs en la instancia de la key (un INSERT masivo).
    Sirve también para cargas diferidas (clientes offline): cada log
    lleva su occurred_at real y created_at marca la recepción.
    Args:
        session (AsyncSession): Sesión de DB.
        instance_id (int): Instancia autenticada por la API key.
        logs (list[LogIn]): Eventos del lote.
    Returns:
        int: Cantidad de logs insertados.
    """
    now = datetime.now()
    rows = [
        {
            "type": log.type,
            "message": log.message,
            "consumer": log.consumer,
            "data": log.data,
            "occurred_at": log.occurred_at,
            "instance_id": instance_id,
            "created_at": now,
        }
        for log in logs
    ]
    await session.execute(insert(Log), rows)
    await session.commit()
    return len(rows)


def build_log_query(
    app_id: int,
    instance: str | None = None,
    instance_id: int | None = None,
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
        instance_id (int | None): id exacto de instancia (keys de lectura).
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
    if instance_id is not None:
        stmt = stmt.where(Log.instance_id == instance_id)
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
