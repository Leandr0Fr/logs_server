"""
Schemas de autenticación.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RegisterIn(BaseModel):
    """Alta de un dev (username + password)."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"username": "dev1", "password": "secreto123"}}
    )

    username: str = Field(
        min_length=3,
        max_length=64,
        pattern=r"^[\w.\-]+$",
        description="Único. Letras, números, punto, guion y guion bajo.",
    )
    password: str = Field(
        min_length=8, max_length=128, description="Mínimo 8 caracteres."
    )


class LoginIn(BaseModel):
    """Credenciales de login."""

    model_config = ConfigDict(
        json_schema_extra={"example": {"username": "dev1", "password": "secreto123"}}
    )

    username: str = Field(description="Username registrado.")
    password: str = Field(description="Password del usuario.")


class TokenOut(BaseModel):
    """Token de sesión emitido en el login."""

    access_token: str = Field(
        description=(
            "Token opaco de sesión. Enviarlo en cada request como header "
            "`Authorization: Bearer <token>`. Expira por inactividad "
            "(TTL en el servidor) o con POST /auth/logout."
        )
    )
    token_type: str = "bearer"


class UserOut(BaseModel):
    """Usuario visible por la API."""

    id: int = Field(description="Id del usuario.")
    username: str = Field(description="Nombre de usuario.")
    roles: list[str] = Field(description="Roles de plataforma (ej. DEV).")
    created_at: datetime = Field(description="Fecha de alta.")
