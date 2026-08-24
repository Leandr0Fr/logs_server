"""
Controlador de apps: instancias y API keys.
"""

from fastapi import APIRouter, Depends, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.session import get_session
from src.dependencies.auth import get_current_user
from src.schemas.project import ApiKeyCreatedOut, ApiKeyIn, ApiKeyOut, InstanceOut
from src.services.app import app as app_service

router = APIRouter(prefix="/apps", tags=["apps"])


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
    Lista las instancias de la app (cualquier miembro del proyecto).

    Las instancias no se crean a mano: aparecen solas la primera vez que
    envían logs con ese nombre (ej. cada cliente o sucursal).
    """
    return await app_service.list_instances(session, user["user_id"], app_id)


@router.post(
    "/{app_id}/keys",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiKeyCreatedOut,
    summary="Genera una API key",
)
async def create_api_key(
    app_id: int,
    payload: ApiKeyIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ApiKeyCreatedOut:
    """
    Genera una API key para que la app pueda enviar logs (`X-API-Key`).

    - Requiere rol **OWNER, EDITOR o WRITER** en el proyecto.
    - La key en texto plano se devuelve **una sola vez**: guardala ya,
      después solo queda su hash y no se puede recuperar.
    """
    created = await app_service.create_api_key(
        session, user["user_id"], app_id, payload.description, payload.scope
    )
    return ApiKeyCreatedOut(**created)


@router.get(
    "/{app_id}/keys",
    response_model=list[ApiKeyOut],
    summary="API keys de la app",
)
async def list_api_keys(
    app_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ApiKeyOut]:
    """
    Lista las API keys de la app (cualquier miembro). Solo muestra el
    `prefix` identificatorio, nunca el secreto.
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
    Revoca la API key: deja de aceptar ingesta de inmediato.

    Requiere rol **OWNER o EDITOR** en el proyecto de la app.
    """
    await app_service.revoke_api_key(session, user["user_id"], key_id)
