"""
Controlador de proyectos: alta, listado, invitaciones y apps.
"""

from fastapi import APIRouter, Depends, status
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database.session import get_session
from src.decorators.user_level import require_level
from src.dependencies.auth import get_current_user
from src.enums.role import PlatformRole
from src.schemas.project import AppIn, AppOut, InviteIn, MemberOut, ProjectIn, ProjectOut
from src.services.app import app as app_service
from src.services.project import project as project_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ProjectOut,
    summary="Crea un proyecto",
)
async def create_project(
    payload: ProjectIn,
    user: dict = Depends(require_level(PlatformRole.DEV, PlatformRole.GOD)),
    session: AsyncSession = Depends(get_session),
) -> ProjectOut:
    """
    Crea un proyecto y deja al creador como OWNER.
    """
    project = await project_service.create_project(
        session, user["user_id"], payload.name
    )
    return ProjectOut(
        id=project.id,
        name=project.name,
        roles=["OWNER"],
        created_at=project.created_at,
    )


@router.get("", response_model=list[ProjectOut], summary="Mis proyectos")
async def list_projects(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectOut]:
    """
    Lista los proyectos donde el usuario es miembro.
    """
    return [
        ProjectOut(**p)
        for p in await project_service.list_projects(session, user["user_id"])
    ]


@router.post(
    "/{project_id}/members",
    status_code=status.HTTP_201_CREATED,
    response_model=MemberOut,
    summary="Invita un usuario al proyecto",
)
async def invite_member(
    project_id: int,
    payload: InviteIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> MemberOut:
    """
    Agrega un usuario existente al proyecto con un rol (solo OWNER).
    """
    member = await project_service.invite_member(
        session, project_id, user["user_id"], payload.username, payload.role
    )
    return MemberOut(**member)


@router.post(
    "/{project_id}/apps",
    status_code=status.HTTP_201_CREATED,
    response_model=AppOut,
    summary="Crea una app en el proyecto",
)
async def create_app(
    project_id: int,
    payload: AppIn,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AppOut:
    """
    Crea una app (requiere OWNER/EDITOR).
    """
    return await app_service.create_app(
        session, user["user_id"], project_id, payload.name
    )


@router.get(
    "/{project_id}/apps",
    response_model=list[AppOut],
    summary="Apps del proyecto",
)
async def list_apps(
    project_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[AppOut]:
    """
    Lista las apps del proyecto (cualquier miembro).
    """
    return await app_service.list_apps(session, user["user_id"], project_id)
