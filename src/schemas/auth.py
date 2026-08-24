"""
Schemas de autenticación.
"""

from datetime import datetime

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    """Alta de un dev (username + password)."""

    username: str = Field(min_length=3, max_length=64, pattern=r"^[\w.\-]+$")
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    """Credenciales de login."""

    username: str
    password: str


class TokenOut(BaseModel):
    """Token de sesión emitido en el login."""

    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    """Usuario visible por la API."""

    id: int
    username: str
    roles: list[str]
    created_at: datetime
