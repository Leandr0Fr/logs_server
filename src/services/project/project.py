"""
Servicio de proyectos: alta, membresías, roles, invitaciones y baja.
"""

from fastapi import HTTPException, status
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.cache.redis import redis_cache
from src.database.models import (
    ApiKey,
    App,
    AppInstance,
    Log,
    Project,
    ProjectMembership,
    ProjectMembershipRole,
    ProjectRole,
    User,
)
from src.dependencies.auth import APIKEY_CACHE_KEY
from src.enums.project_role import ProjectRoleName

# Roles que pueden gestionar cada acción del proyecto.
CAN_INVITE = {ProjectRoleName.OWNER.value}
CAN_EDIT = {ProjectRoleName.OWNER.value, ProjectRoleName.EDITOR.value}
CAN_WRITE = CAN_EDIT | {ProjectRoleName.WRITER.value}
CAN_DELETE = {ProjectRoleName.OWNER.value}


async def get_member_roles(
    session: AsyncSession, user_id: int, project_id: int
) -> set[str]:
    """
    Roles del usuario dentro de un proyecto.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        project_id (int): id del proyecto.
    Returns:
        set[str]: Nombres de rol (vacío si no es miembro).
    """
    result = await session.exec(
        select(ProjectRole.name)
        .join(
            ProjectMembershipRole,
            ProjectMembershipRole.project_role_id == ProjectRole.id,
        )
        .join(
            ProjectMembership,
            ProjectMembership.id == ProjectMembershipRole.membership_id,
        )
        .where(
            ProjectMembership.user_id == user_id,
            ProjectMembership.project_id == project_id,
        )
    )
    return set(result.all())


async def ensure_project_role(
    session: AsyncSession,
    user_id: int,
    project_id: int,
    allowed: set[str] | None = None,
) -> set[str]:
    """
    Exige membresía en el proyecto y, opcionalmente, alguno de los roles dados.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        project_id (int): id del proyecto.
        allowed (set[str] | None): Roles permitidos; None = cualquier miembro.
    Returns:
        set[str]: Roles del usuario en el proyecto.
    """
    roles = await get_member_roles(session, user_id, project_id)
    if not roles:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail="Proyecto no encontrado"
        )
    if allowed is not None and not roles & allowed:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail=f"Se requiere rol de proyecto: {', '.join(sorted(allowed))}",
        )
    return roles


async def _add_membership(
    session: AsyncSession, user_id: int, project_id: int, role_name: str
) -> ProjectMembership:
    """Crea membership + rol de proyecto (sin commit)."""
    result = await session.exec(
        select(ProjectRole).where(ProjectRole.name == role_name)
    )
    role = result.first()
    if role is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Rol de proyecto {role_name} no inicializado",
        )
    membership = ProjectMembership(user_id=user_id, project_id=project_id)
    session.add(membership)
    await session.flush()
    session.add(
        ProjectMembershipRole(membership_id=membership.id, project_role_id=role.id)
    )
    return membership


async def create_project(session: AsyncSession, user_id: int, name: str) -> Project:
    """
    Crea un proyecto y deja al creador como OWNER.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del creador.
        name (str): Nombre del proyecto.
    Returns:
        Project: Proyecto creado.
    """
    project = Project(name=name)
    session.add(project)
    await session.flush()
    await _add_membership(session, user_id, project.id, ProjectRoleName.OWNER.value)
    await session.commit()
    await session.refresh(project)
    return project


async def list_projects(session: AsyncSession, user_id: int) -> list[dict]:
    """
    Proyectos donde el usuario es miembro, con sus roles.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
    Returns:
        list[dict]: Proyectos con roles.
    """
    result = await session.exec(
        select(Project).join(
            ProjectMembership, ProjectMembership.project_id == Project.id
        ).where(ProjectMembership.user_id == user_id)
    )
    projects = result.all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "roles": sorted(await get_member_roles(session, user_id, p.id)),
            "created_at": p.created_at,
        }
        for p in projects
    ]


async def delete_project(
    session: AsyncSession, user_id: int, project_id: int
) -> None:
    """
    Elimina un proyecto completo (requiere OWNER): apps, instancias,
    API keys, logs y membresías. Irreversible.
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario.
        project_id (int): id del proyecto.
    Returns:
        None
    """
    await ensure_project_role(session, user_id, project_id, CAN_DELETE)

    app_ids = select(App.id).where(App.project_id == project_id)
    instance_ids = select(AppInstance.id).where(AppInstance.app_id.in_(app_ids))
    membership_ids = select(ProjectMembership.id).where(
        ProjectMembership.project_id == project_id
    )

    # Los hashes de las keys, antes de borrarlas: hay que invalidar su cache
    # para que dejen de servir ya y no cuando expire el TTL.
    key_hashes = (
        await session.exec(
            select(ApiKey.key_hash).where(ApiKey.instance_id.in_(instance_ids))
        )
    ).all()

    # Sin ON DELETE CASCADE en el esquema: se borra de hoja a raíz.
    await session.execute(delete(Log).where(Log.instance_id.in_(instance_ids)))
    await session.execute(delete(ApiKey).where(ApiKey.instance_id.in_(instance_ids)))
    await session.execute(delete(AppInstance).where(AppInstance.app_id.in_(app_ids)))
    await session.execute(delete(App).where(App.project_id == project_id))
    await session.execute(
        delete(ProjectMembershipRole).where(
            ProjectMembershipRole.membership_id.in_(membership_ids)
        )
    )
    await session.execute(
        delete(ProjectMembership).where(ProjectMembership.project_id == project_id)
    )
    await session.execute(delete(Project).where(Project.id == project_id))
    await session.commit()

    for key_hash in key_hashes:
        await redis_cache.client.delete(APIKEY_CACHE_KEY.format(key_hash=key_hash))


async def list_members(
    session: AsyncSession, user_id: int, project_id: int
) -> list[dict]:
    """
    Miembros del proyecto con sus roles (cualquier miembro puede verlos).
    Args:
        session (AsyncSession): Sesión de DB.
        user_id (int): id del usuario que consulta.
        project_id (int): id del proyecto.
    Returns:
        list[dict]: Miembros con username y roles.
    """
    await ensure_project_role(session, user_id, project_id)
    result = await session.exec(
        select(User.id, User.username, ProjectRole.name)
        .join(ProjectMembership, ProjectMembership.user_id == User.id)
        .join(
            ProjectMembershipRole,
            ProjectMembershipRole.membership_id == ProjectMembership.id,
        )
        .join(ProjectRole, ProjectRole.id == ProjectMembershipRole.project_role_id)
        .where(ProjectMembership.project_id == project_id)
        .order_by(User.username)
    )
    members: dict[int, dict] = {}
    for member_id, username, role_name in result.all():
        member = members.setdefault(
            member_id, {"user_id": member_id, "username": username, "roles": []}
        )
        member["roles"].append(role_name)
    return list(members.values())


async def invite_member(
    session: AsyncSession,
    project_id: int,
    inviter_id: int,
    username: str,
    role: ProjectRoleName,
) -> dict:
    """
    Invita (agrega) un usuario existente al proyecto con un rol.
    Args:
        session (AsyncSession): Sesión de DB.
        project_id (int): id del proyecto.
        inviter_id (int): id de quien invita (debe ser OWNER).
        username (str): Username del invitado.
        role (ProjectRoleName): Rol a otorgar.
    Returns:
        dict: Miembro agregado con sus roles.
    """
    await ensure_project_role(session, inviter_id, project_id, CAN_INVITE)

    result = await session.exec(
        select(User).where(User.username == username, User.is_active == True)  # noqa: E712
    )
    invited = result.first()
    if invited is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    try:
        await _add_membership(session, invited.id, project_id, role.value)
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="El usuario ya es miembro"
        ) from exc

    return {
        "user_id": invited.id,
        "username": invited.username,
        "roles": [role.value],
    }
