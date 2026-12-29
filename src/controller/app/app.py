"""
Controlador de apps: edición, instancias y API keys.
"""

from fastapi import APIRouter, Depends, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.session import get_session
from src.dependencies.auth import get_current_user
from src.schemas.log import IngestIn, IngestOut
from src.schemas.project import (
    ApiKeyCreatedOut,
    ApiKeyIn,
    ApiKeyOut,
    AppOut,
    AppUpdateIn,
    InstanceIn,
    InstanceOut,
)
from src.services.app import app as app_service
from src.services.log import log as log_service
from src.services.project.project import CAN_WRITE, ensure_project_role

router = APIRouter(prefix="/apps", tags=["apps"])


@router.patch(
    "/{app_id}",
    response_model=AppOut,
    summary="Edita una app",
)
async def update_app(
    app_id: int,
    payload: AppUpdateIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppOut:
    """
    Edita el nombre y/o la estructura declarada de los logs (`log_schema`).

    - Solo se actualiza lo que se envía.
    - Requiere rol **OWNER o EDITOR** en el proyecto.
    """
    return await app_service.update_app(
        session,
        user["user_id"],
        app_id,
        name=payload.name,
        log_schema=(
            [field.model_dump() for field in payload.log_schema]
            if payload.log_schema is not None
            else None
        ),
    )


@router.post(
    "/{app_id}/instances",
    status_code=status.HTTP_201_CREATED,
    response_model=InstanceOut,
    summary="Crea una instancia (entorno)",
)
async def create_instance(
    app_id: int,
    payload: InstanceIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> InstanceOut:
    """
    Crea una instancia/entorno de la app (ej. **dev**, **production**).

    Cada instancia tiene sus propias API keys: una key de dev robada no
    puede tocar producción.

    - Requiere rol **OWNER o EDITOR** en el proyecto.
    - Errores: **409** si ya existe una instancia con ese nombre.
    """
    return await app_service.create_instance(session, user["user_id"], app_id, payload.name)


@router.get(
    "/{app_id}/instances",
    response_model=list[InstanceOut],
    summary="Instancias de la app",
)
async def list_instances(
    app_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[InstanceOut]:
    """
    Lista las instancias/entornos de la app (cualquier miembro del proyecto).
    """
    return await app_service.list_instances(session, user["user_id"], app_id)


@router.post(
    "/instances/{instance_id}/keys",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiKeyCreatedOut,
    summary="Genera una API key para la instancia",
)
async def create_api_key(
    instance_id: int,
    payload: ApiKeyIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ApiKeyCreatedOut:
    """
    Genera una API key de la instancia para enviar/leer logs (`X-API-Key`).

    - La key queda **atada a la instancia**: la ingesta no necesita indicar
      instancia, y una key de lectura solo ve los logs de su instancia.
    - Requiere rol **OWNER, EDITOR o WRITER** en el proyecto.
    - La key en texto plano se devuelve **una sola vez**: guardala ya,
      después solo queda su hash y no se puede recuperar.
    - Para **rotar**: generá una key nueva, actualizá la app cliente y
      revocá la vieja.
    """
    created = await app_service.create_api_key(
        session, user["user_id"], instance_id, payload.description, payload.scope
    )
    return ApiKeyCreatedOut(**created)


@router.post(
    "/instances/{instance_id}/logs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=IngestOut,
    summary="Carga manual de logs (sesión)",
)
async def import_logs(
    instance_id: int,
    payload: IngestIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> IngestOut:
    """
    Carga logs en la instancia con la **sesión de usuario** (sin API key).

    Pensado para la carga diferida desde la UI: un cliente sin internet (o
    con el server caído) acumula sus logs y alguien los sube después desde
    un archivo. Mandá `occurred_at` con la fecha original de cada evento.

    - Hasta **10.000 logs** por request (repetí para archivos más grandes).
    - Requiere rol **OWNER, EDITOR o WRITER** en el proyecto.
    """
    instance = await app_service.get_instance_or_404(session, instance_id)
    app = await app_service.get_app_or_404(session, instance.app_id)
    await ensure_project_role(session, user["user_id"], app.project_id, CAN_WRITE)
    accepted = await log_service.ingest_logs(session, instance_id, payload.logs)
    return IngestOut(accepted=accepted)


@router.get(
    "/{app_id}/keys",
    response_model=list[ApiKeyOut],
    summary="API keys de la app (todas las instancias)",
)
async def list_api_keys(
    app_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ApiKeyOut]:
    """
    Lista las API keys de todas las instancias de la app (cualquier
    miembro). Solo muestra el `prefix` identificatorio, nunca el secreto.
    """
    return await app_service.list_api_keys(session, user["user_id"], app_id)


@router.delete(
    "/keys/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoca una API key",
)
async def revoke_api_key(
    key_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """
    Revoca la API key: deja de aceptar ingesta/lectura de inmediato.

    Requiere rol **OWNER o EDITOR** en el proyecto de la app.
    """
    await app_service.revoke_api_key(session, user["user_id"], key_id)
