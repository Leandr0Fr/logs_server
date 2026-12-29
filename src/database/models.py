"""
Modelos de la base de datos.
"""

from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, Relationship, SQLModel

from src.enums.api_key import ApiKeyScope
from src.enums.log import LogType


class User(SQLModel, table=True):
    """Usuario de la plataforma (devs / GOD)."""

    __tablename__ = "user"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True, nullable=False)
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )

    credentials: list["Credential"] = Relationship(back_populates="user")
    user_roles: list["UserRole"] = Relationship(back_populates="user")
    memberships: list["ProjectMembership"] = Relationship(back_populates="user")
    api_keys: list["ApiKey"] = Relationship(back_populates="user")


class Credential(SQLModel, table=True):
    """Credencial de login (password hasheado)."""

    __tablename__ = "credential"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", nullable=False, index=True)
    hashed_password: str = Field(nullable=False)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )

    user: "User" = Relationship(back_populates="credentials")


class Role(SQLModel, table=True):
    """Rol de plataforma (GOD, DEV, USER)."""

    __tablename__ = "role"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True, nullable=False)

    user_roles: list["UserRole"] = Relationship(back_populates="role")


class UserRole(SQLModel, table=True):
    """Asociación N:M entre User y Role."""

    __tablename__ = "userrole"
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_userrole_user_role"),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", nullable=False, index=True)
    role_id: int = Field(foreign_key="role.id", nullable=False, index=True)

    user: "User" = Relationship(back_populates="user_roles")
    role: "Role" = Relationship(back_populates="user_roles")


class Project(SQLModel, table=True):
    """Proyecto: capa de miembros y roles antes de las apps."""

    __tablename__ = "project"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(nullable=False)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )
    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            onupdate=datetime.now,
            nullable=False,
        )
    )

    memberships: list["ProjectMembership"] = Relationship(back_populates="project")
    apps: list["App"] = Relationship(back_populates="project")


class ProjectRole(SQLModel, table=True):
    """Rol de proyecto (OWNER, EDITOR, WRITER, READER)."""

    __tablename__ = "projectrole"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True, nullable=False)

    membership_roles: list["ProjectMembershipRole"] = Relationship(
        back_populates="project_role"
    )


class ProjectMembership(SQLModel, table=True):
    """Membresía de un usuario en un proyecto."""

    __tablename__ = "projectmembership"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "project_id",
            name="uq_projectmembership_user_project",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", nullable=False, index=True)
    project_id: int = Field(foreign_key="project.id", nullable=False, index=True)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )

    user: "User" = Relationship(back_populates="memberships")
    project: "Project" = Relationship(back_populates="memberships")
    membership_roles: list["ProjectMembershipRole"] = Relationship(
        back_populates="membership"
    )


class ProjectMembershipRole(SQLModel, table=True):
    """Roles de un membership dentro del proyecto (1..N)."""

    __tablename__ = "projectmembershiprole"
    __table_args__ = (
        UniqueConstraint(
            "membership_id",
            "project_role_id",
            name="uq_projectmembershiprole_membership_role",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    membership_id: int = Field(
        foreign_key="projectmembership.id", nullable=False, index=True
    )
    project_role_id: int = Field(
        foreign_key="projectrole.id", nullable=False, index=True
    )

    membership: "ProjectMembership" = Relationship(back_populates="membership_roles")
    project_role: "ProjectRole" = Relationship(back_populates="membership_roles")


class App(SQLModel, table=True):
    """Aplicación perteneciente a un proyecto."""

    __tablename__ = "app"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_app_project_name"),
    )

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id", nullable=False, index=True)
    name: str = Field(nullable=False)
    # Estructura declarada del payload `data` de los logs: lista de
    # {"name": str, "type": "string"|"number"|"boolean"}. Documentación
    # viva para la UI y los devs; no se valida en la ingesta (un cliente
    # viejo no debe perder logs por un campo de más o de menos).
    log_schema: list | None = Field(default=None, sa_column=Column(JSONB, nullable=True))
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )
    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            onupdate=datetime.now,
            nullable=False,
        )
    )

    project: "Project" = Relationship(back_populates="apps")
    instances: list["AppInstance"] = Relationship(back_populates="app")


class AppInstance(SQLModel, table=True):
    """Instancia/entorno de una app (ej. dev, production). Cada una tiene sus keys."""

    __tablename__ = "appinstance"
    __table_args__ = (
        UniqueConstraint("app_id", "name", name="uq_appinstance_app_name"),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(nullable=False)
    app_id: int = Field(foreign_key="app.id", nullable=False, index=True)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )

    app: "App" = Relationship(back_populates="instances")
    logs: list["Log"] = Relationship(back_populates="instance")
    api_keys: list["ApiKey"] = Relationship(back_populates="instance")


class ApiKey(SQLModel, table=True):
    """API key de una instancia (token de máquina), generada por un User.

    Atada a la instancia: una key de dev robada no toca producción, y la
    ingesta ya sabe a qué instancia van los logs sin pedirlo en el payload.
    """

    __tablename__ = "apikey"

    id: int | None = Field(default=None, primary_key=True)
    key_hash: str = Field(index=True, unique=True, nullable=False)
    prefix: str = Field(index=True, nullable=False)
    # Permiso de la key: una de escritura robada no puede leer, y viceversa.
    scope: ApiKeyScope = Field(default=ApiKeyScope.WRITE, nullable=False)
    description: str | None = Field(default=None, nullable=True)
    is_active: bool = Field(default=True, nullable=False)

    instance_id: int = Field(foreign_key="appinstance.id", nullable=False, index=True)
    user_id: int = Field(foreign_key="user.id", nullable=False, index=True)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )

    instance: "AppInstance" = Relationship(back_populates="api_keys")
    user: "User" = Relationship(back_populates="api_keys")


class Log(SQLModel, table=True):
    """Evento de log asociado a una AppInstance."""

    __tablename__ = "log"
    __table_args__ = (
        # Cubre el patrón de consulta: filtrar por instancia y paginar por id desc.
        Index("ix_log_instance_id_id", "instance_id", "id"),
        # Filtros de contención sobre el payload JSON (data @> {...}).
        # jsonb_path_ops: más chico y rápido que el default; solo soporta @>,
        # que es el único operador que usa la API.
        Index(
            "ix_log_data_gin",
            "data",
            postgresql_using="gin",
            postgresql_ops={"data": "jsonb_path_ops"},
        ),
    )
    # ponytail: crecimiento sin límite; agregar retención (DELETE por lotes vía
    # cron) o particionado por fecha cuando la tabla pase de decenas de millones.

    # BIGINT: a miles de logs/s un int de 32 bits se agota en días.
    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, primary_key=True, autoincrement=True),
    )
    type: LogType = Field(nullable=False)
    message: str = Field(nullable=False)
    consumer: str | None = Field(default=None, nullable=True, index=True)
    # Payload JSON libre del evento (objeto clave/valor).
    data: dict[str, object] | None = Field(
        default=None, sa_column=Column(JSONB, nullable=True)
    )

    instance_id: int = Field(foreign_key="appinstance.id", nullable=False, index=True)
    instance: "AppInstance" = Relationship(back_populates="logs")

    occurred_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=datetime.now,
            nullable=False,
        )
    )
