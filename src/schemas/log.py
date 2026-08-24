"""
Schemas de ingesta y consulta de logs.
"""

from datetime import datetime

from pydantic import BaseModel, Field

from src.enums.log import LogType


class LogIn(BaseModel):
    """Un evento de log enviado por una app."""

    type: LogType
    message: str = Field(min_length=1, max_length=10_000)
    consumer: str | None = Field(default=None, max_length=128)
    occurred_at: datetime | None = None
    # Payload libre definido por el dev (ej. {"cuit": "...", "sucursal": "..."})
    data: dict | None = None


class IngestIn(BaseModel):
    """Lote de logs de una instancia (la instancia se auto-crea)."""

    instance: str = Field(min_length=1, max_length=128)
    logs: list[LogIn] = Field(min_length=1, max_length=1000)


class IngestOut(BaseModel):
    """Resultado de la ingesta."""

    accepted: int


class LogOut(BaseModel):
    """Log devuelto por la consulta."""

    id: int
    instance: str
    type: LogType
    message: str
    consumer: str | None
    data: dict | None
    occurred_at: datetime | None
    created_at: datetime


class LogPage(BaseModel):
    """Página de logs con cursor para la siguiente."""

    items: list[LogOut]
    next_before_id: int | None
