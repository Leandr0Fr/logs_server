"""
Controlador de logs: ingesta por API key y consulta por usuario.
"""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.session import get_session
from src.dependencies.auth import get_ingest_app_id, get_query_identity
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
    Recibe hasta **1000 logs de una instancia** de la app autenticada.

    - Autenticación: header `X-API-Key` (generada en `POST /apps/{id}/keys`).
    - La instancia se **crea sola** la primera vez que envía logs.
    - Cada log admite `consumer` (ej. CUIT del cliente) y `data` (JSON libre
      con la estructura que necesites) para después filtrar en `GET /logs`.
    - Errores: **401** si la key es inválida o fue revocada,
      **422** si el lote no valida.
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
    Carga diferida para **clientes sin internet**: suben todo lo acumulado
    de una vez cuando recuperan conexión.

    - Autenticación: header `X-API-Key`.
    - Acepta varios grupos instancia+logs: hasta **100 grupos** y
      **10.000 logs** en total, insertados en un solo INSERT masivo.
    - Mandá `occurred_at` en cada log con la fecha **original** del evento;
      `created_at` queda como el momento de recepción en el servidor.
    - Errores: **401** key inválida/revocada, **422** si supera los topes.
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
    identity: dict = Depends(get_query_identity),
    session: AsyncSession = Depends(get_session),
) -> LogPage:
    """
    Consulta paginada de logs de una app, del más nuevo al más viejo.

    - Autenticación (una de dos):
      `Authorization: Bearer <token>` siendo **miembro del proyecto** dueño
      de la app, o header `X-API-Key` con una key de scope **READ** o
      **READ_WRITE** (solo puede leer los logs de su propia app).
    - Filtros combinables: `instance`, `type`, `consumer` (ej. CUIT),
      `from_date`/`to_date` y `data` con contención JSONB — ej.
      `data={"sucursal": "Centro"}` matchea los logs cuyo payload contiene
      ese par clave/valor (usa índice GIN, es rápido).
    - Paginación por cursor: si `next_before_id` no es null, repetí la
      consulta agregando `before_id=<ese valor>`.
    - Errores: **401** sin sesión, **404** si la app no existe o no sos
      miembro del proyecto.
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

    if "key_app_id" in identity and identity["key_app_id"] != app_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail="La key solo puede leer logs de su app"
        )

    page = await log_service.query_logs(
        session,
        identity.get("user_id"),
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
