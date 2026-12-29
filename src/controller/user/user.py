"""
Controlador de usuarios: administración exclusiva del rol GOD.
"""

from fastapi import APIRouter, Depends, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.session import get_session
from src.decorators.user_level import require_level
from src.enums.role import PlatformRole
from src.schemas.auth import UserCreateIn, UserOut, UserUpdateIn
from src.services.auth import auth as auth_service

router = APIRouter(prefix="/users", tags=["users"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UserOut,
    summary="Crea un usuario DEV (solo GOD)",
)
async def create_user(
    payload: UserCreateIn,
    _admin: dict = Depends(require_level(PlatformRole.GOD)),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    """
    Crea un usuario con rol **DEV**: puede crear proyectos, apps, API keys
    e invitar a otros devs a sus proyectos.

    No hay registro público: los usuarios los da de alta el administrador.
    Errores: **403** sin rol GOD, **409** si el username ya existe.
    """
    user = await auth_service.register(session, payload.username, payload.password)
    return UserOut(
        id=user.id,
        username=user.username,
        roles=await auth_service.get_user_roles(session, user.id),
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.get("", response_model=list[UserOut], summary="Lista usuarios (solo GOD)")
async def list_users(
    _admin: dict = Depends(require_level(PlatformRole.GOD)),
    session: AsyncSession = Depends(get_session),
) -> list[UserOut]:
    """
    Todos los usuarios de la plataforma con sus roles y estado.
    """
    return [UserOut(**user) for user in await auth_service.list_users(session)]


@router.patch(
    "/{user_id}",
    response_model=UserOut,
    summary="Activa/desactiva un usuario (solo GOD)",
)
async def update_user(
    user_id: int,
    payload: UserUpdateIn,
    _admin: dict = Depends(require_level(PlatformRole.GOD)),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    """
    Desactiva (o reactiva) un usuario. Desactivado no puede loguearse;
    la sesión que ya tenga abierta expira sola por TTL (24 h máximo).
    """
    user = await auth_service.set_user_active(session, user_id, payload.is_active)
    return UserOut(
        id=user.id,
        username=user.username,
        roles=await auth_service.get_user_roles(session, user.id),
        is_active=user.is_active,
        created_at=user.created_at,
    )
