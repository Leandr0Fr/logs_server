"""
Controlador de logs: ingesta por API key y consulta por usuario.
"""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.session import get_session
from src.dependencies.auth import get_current_user, get_ingest_app_id
from src.enums.log import LogType
from src.schemas.log import BatchIn, IngestIn, IngestOut, LogPage
from src.services.log import log as log_service

router = APIRouter(prefix="/logs", tags=["logs"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=IngestOut,
    summary="Ingesta de logs (X-API-Key)",
)
async def ingest(
    payload: IngestIn,
    app_id: int = Depends(get_ingest_app_id),
    session: AsyncSession = Depends(get_session),
) -> IngestOut:
    """
    Recibe un lote de logs de una instancia de la app autenticada.
    La instancia se crea automáticamente si no existe.
    """
    accepted = await log_service.ingest_logs(session, app_id, payload)
    return IngestOut(accepted=accepted)


@router.post(
    "/batch",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=IngestOut,
    summary="Carga diferida de logs (X-API-Key)",
)
async def ingest_batch(
    payload: BatchIn,
    app_id: int = Depends(get_ingest_app_id),
    session: AsyncSession = Depends(get_session),
) -> IngestOut:
    """
    Recibe logs acumulados (ej. clientes sin internet): varios grupos
    instancia+logs, hasta 10.000 logs en un request. Cada log puede traer
    su occurred_at original.
    """
    accepted = await log_service.ingest_batches(session, app_id, payload.batches)
    return IngestOut(accepted=accepted)


@router.get("", response_model=LogPage, summary="Consulta de logs")
async def query(
    app_id: int = Query(..., description="App a consultar"),
    instance: str | None = Query(None, description="Nombre de instancia"),
    log_type: LogType | None = Query(None, alias="type", description="Tipo de log"),
    consumer: str | None = Query(None, description="Consumidor (ej. CUIT)"),
    data: str | None = Query(
        None, description='Filtro JSONB de contención, ej. {"sucursal": "Centro"}'
    ),
    from_date: datetime | None = Query(None, description="Desde (created_at)"),
    to_date: datetime | None = Query(None, description="Hasta (created_at)"),
    before_id: int | None = Query(None, description="Cursor: id menor a este"),
    limit: int = Query(100, ge=1, le=log_service.MAX_PAGE_SIZE),
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> LogPage:
    """
    Consulta paginada de logs de una app (requiere ser miembro del proyecto).
    """
    data_filter = None
    if data is not None:
        try:
            data_filter = json.loads(data)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, detail="data no es JSON válido"
            ) from exc
        if not isinstance(data_filter, dict):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY, detail="data debe ser un objeto"
            )

    page = await log_service.query_logs(
        session,
        user["user_id"],
        app_id,
        instance=instance,
        log_type=log_type,
        consumer=consumer,
        data=data_filter,
        from_date=from_date,
        to_date=to_date,
        before_id=before_id,
        limit=limit,
    )
    return LogPage(**page)
