"""
Controlador de autenticación.
"""

from fastapi import APIRouter, Depends, Request, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config.settings import settings
from src.database.session import get_session
from src.dependencies.auth import get_bearer_token, get_current_user
from src.dependencies.rate_limit import check_rate
from src.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut
from src.services.auth import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserOut,
    summary="Registra un dev nuevo",
)
async def register(
    payload: RegisterIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    """
    Crea un usuario con rol **DEV**: puede crear proyectos, apps, API keys
    e invitar a otros devs.

    - No requiere autenticación. Rate limit por IP.
    - Errores: **409** si el username ya existe, **429** por rate limit.
    """
    await check_rate(f"auth:{request.client.host}", settings.RATE_LIMIT_AUTH_PER_MIN)
    user = await auth_service.register(session, payload.username, payload.password)
    return UserOut(
        id=user.id,
        username=user.username,
        roles=await auth_service.get_user_roles(session, user.id),
        created_at=user.created_at,
    )


@router.post("/login", response_model=TokenOut, summary="Inicia sesión")
async def login(
    payload: LoginIn,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    """
    Valida credenciales y devuelve el token de sesión.

    Usalo en los demás endpoints como `Authorization: Bearer <token>`.
    Expira solo (TTL del servidor) o con `POST /auth/logout`.
    Rate limit por IP contra fuerza bruta.
    Errores: **401** si las credenciales no son válidas, **429** por rate limit.
    """
    await check_rate(f"auth:{request.client.host}", settings.RATE_LIMIT_AUTH_PER_MIN)
    token = await auth_service.login(session, payload.username, payload.password)
    return TokenOut(access_token=token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cierra la sesión actual",
)
async def logout(request: Request, _user: dict = Depends(get_current_user)) -> None:
    """
    Invalida el token de sesión actual: deja de servir inmediatamente.
    """
    await auth_service.logout(get_bearer_token(request))


@router.get("/me", summary="Sesión actual")
async def me(user: dict = Depends(get_current_user)) -> dict:
    """
    Devuelve la sesión actual: `user_id`, `username` y `roles`.
    Útil para verificar que el token sigue vivo.
    """
    return user
