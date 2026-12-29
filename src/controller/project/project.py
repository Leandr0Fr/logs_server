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
    Crea un proyecto y deja al creador como **OWNER**.

    Un proyecto agrupa apps y miembros: los logs se comparten invitando
    devs con `POST /projects/{id}/members`.
    Requiere rol de plataforma DEV (todo usuario registrado lo tiene).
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


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Elimina un proyecto",
)
async def delete_project(
    project_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """
    Elimina el proyecto **completo**: apps, instancias, API keys, logs y
    membresías. Las keys dejan de servir al instante. **Irreversible.**

    - Requiere rol **OWNER** en el proyecto.
    - Errores: **403** sin rol OWNER, **404** si no existe o no sos miembro.
    """
    await project_service.delete_project(session, user["user_id"], project_id)


@router.get("", response_model=list[ProjectOut], summary="Mis proyectos")
async def list_projects(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ProjectOut]:
    """
    Lista los proyectos donde el usuario es miembro, con sus roles en cada uno.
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
    Agrega un usuario **ya registrado** al proyecto con un rol.

    - Solo el **OWNER** puede invitar.
    - Roles: OWNER (gestiona miembros), EDITOR (crea apps y keys),
      WRITER (crea keys), READER (solo lee logs).
    - Errores: **403** si no sos OWNER, **404** si el username no existe,
      **409** si ya es miembro.
    """
    member = await project_service.invite_member(
        session, project_id, user["user_id"], payload.username, payload.role
    )
    return MemberOut(**member)


@router.get(
    "/{project_id}/members",
    response_model=list[MemberOut],
    summary="Miembros del proyecto",
)
async def list_members(
    project_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MemberOut]:
    """
    Lista los miembros del proyecto con sus roles (cualquier miembro).
    """
    return [
        MemberOut(**member)
        for member in await project_service.list_members(
            session, user["user_id"], project_id
        )
    ]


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
    Crea una app dentro del proyecto. Una app agrupa instancias
    (entornos como dev/production, cada una con sus API keys) y puede
    declarar la estructura de sus logs (`log_schema`).

    Los niveles de log (INFO, DEBUG, WARNING, ERROR, CRITICAL) son fijos
    del sistema; `log_schema` describe solo el payload `data`.

    - Requiere rol **OWNER o EDITOR** en el proyecto.
    - Errores: **403** sin rol suficiente, **409** si el nombre ya existe
      en el proyecto.
    """
    return await app_service.create_app(
        session,
        user["user_id"],
        project_id,
        payload.name,
        log_schema=(
            [field.model_dump() for field in payload.log_schema]
            if payload.log_schema is not None
            else None
        ),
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
    Lista las apps del proyecto (cualquier miembro). El `id` de cada app
    es el que se usa en `GET /logs?app_id=...`.
    """
    return await app_service.list_apps(session, user["user_id"], project_id)
