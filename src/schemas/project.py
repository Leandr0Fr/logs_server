"""
Schemas de proyectos, apps y API keys.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from src.enums.project_role import ProjectRoleName


class ProjectIn(BaseModel):
    """Alta de proyecto."""

    name: str = Field(min_length=1, max_length=128)


class ProjectOut(BaseModel):
    """Proyecto con los roles del usuario actual."""

    id: int
    name: str
    roles: list[str]
    created_at: datetime


class InviteIn(BaseModel):
    """Invitación de un usuario existente al proyecto."""

    username: str
    role: ProjectRoleName = ProjectRoleName.READER


class MemberOut(BaseModel):
    """Miembro de un proyecto."""

    user_id: int
    username: str
    roles: list[str]


class AppIn(BaseModel):
    """Alta de app dentro de un proyecto."""

    name: str = Field(min_length=1, max_length=128)


class AppOut(BaseModel):
    """App de un proyecto."""

    id: int
    project_id: int
    name: str
    created_at: datetime


class InstanceOut(BaseModel):
    """Instancia de una app."""

    id: int
    name: str
    created_at: datetime


class ApiKeyIn(BaseModel):
    """Alta de API key para una app."""

    description: str | None = Field(default=None, max_length=256)


class ApiKeyOut(BaseModel):
    """API key visible (nunca expone el secreto)."""

    id: int
    prefix: str
    description: str | None
    is_active: bool
    created_at: datetime


class ApiKeyCreatedOut(ApiKeyOut):
    """Respuesta del alta: incluye la key en texto plano UNA sola vez."""

    key: str
