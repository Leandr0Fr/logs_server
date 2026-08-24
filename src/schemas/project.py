"""
Schemas de proyectos, apps y API keys.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.enums.api_key import ApiKeyScope
from src.enums.project_role import ProjectRoleName


class ProjectIn(BaseModel):
    """Alta de proyecto."""

    model_config = ConfigDict(json_schema_extra={"example": {"name": "Posta Go"}})

    name: str = Field(
        min_length=1, max_length=128, description="Nombre del proyecto."
    )


class ProjectOut(BaseModel):
    """Proyecto con los roles del usuario actual."""

    id: int = Field(description="Id del proyecto.")
    name: str = Field(description="Nombre del proyecto.")
    roles: list[str] = Field(
        description="Roles del usuario actual en este proyecto (ej. OWNER)."
    )
    created_at: datetime = Field(description="Fecha de creación.")


class InviteIn(BaseModel):
    """Invitación de un usuario existente al proyecto."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"username": "dev2", "role": "READER"}}
    )

    username: str = Field(
        description="Username de un usuario ya registrado en la plataforma."
    )
    role: ProjectRoleName = Field(
        default=ProjectRoleName.READER,
        description=(
            "Rol en el proyecto: OWNER (gestiona miembros), EDITOR (crea apps "
            "y keys), WRITER (crea keys), READER (solo lee logs)."
        ),
    )


class MemberOut(BaseModel):
    """Miembro de un proyecto."""

    user_id: int = Field(description="Id del usuario.")
    username: str = Field(description="Username del miembro.")
    roles: list[str] = Field(description="Roles del miembro en el proyecto.")


class AppIn(BaseModel):
    """Alta de app dentro de un proyecto."""

    model_config = ConfigDict(json_schema_extra={"example": {"name": "posta-go-api"}})

    name: str = Field(
        min_length=1,
        max_length=128,
        description="Nombre de la app, único dentro del proyecto.",
    )


class AppOut(BaseModel):
    """App de un proyecto."""

    id: int = Field(description="Id de la app (usarlo en /apps/{id} y GET /logs).")
    project_id: int = Field(description="Proyecto al que pertenece.")
    name: str = Field(description="Nombre de la app.")
    created_at: datetime = Field(description="Fecha de creación.")


class InstanceOut(BaseModel):
    """Instancia de una app."""

    id: int = Field(description="Id de la instancia.")
    name: str = Field(
        description="Nombre con el que la app la reportó al ingerir logs."
    )
    created_at: datetime = Field(description="Primera vez que envió logs.")


class ApiKeyIn(BaseModel):
    """Alta de API key para una app."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"description": "key de producción", "scope": "WRITE"}
        }
    )

    description: str | None = Field(
        default=None,
        max_length=256,
        description="Nota libre para reconocer la key (ej. entorno o cliente).",
    )
    scope: ApiKeyScope = Field(
        default=ApiKeyScope.WRITE,
        description=(
            "Permiso de la key: WRITE (solo ingesta; robada no puede leer), "
            "READ (solo consulta; robada no puede inyectar logs), "
            "READ_WRITE (ambas). Usá el mínimo necesario."
        ),
    )


class ApiKeyOut(BaseModel):
    """API key visible (nunca expone el secreto)."""

    id: int = Field(description="Id de la key (usarlo para revocarla).")
    prefix: str = Field(
        description="Fragmento visible para identificar la key: lg_<prefix>_..."
    )
    description: str | None = Field(description="Nota libre de la key.")
    scope: ApiKeyScope = Field(description="Permiso: READ, WRITE o READ_WRITE.")
    is_active: bool = Field(description="False si fue revocada.")
    created_at: datetime = Field(description="Fecha de creación.")


class ApiKeyCreatedOut(ApiKeyOut):
    """Respuesta del alta: incluye la key en texto plano UNA sola vez."""

    key: str = Field(
        description=(
            "API key completa en texto plano. Guardala ahora: solo se "
            "persiste su hash y no se puede volver a consultar."
        )
    )
