"""
Schemas de ingesta y consulta de logs.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.enums.log import LogType


class LogIn(BaseModel):
    """Un evento de log enviado por una app."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "type": "ERROR",
                "message": "Falló la impresión del ticket",
                "consumer": "20-12345678-9",
                "occurred_at": "2026-08-20T10:15:00Z",
                "data": {"cuit": "20-12345678-9", "sucursal": "Centro", "ticket": 4412},
            }
        }
    )

    type: LogType = Field(
        description="Severidad: INFO, DEBUG, WARNING, ERROR o CRITICAL."
    )
    message: str = Field(
        min_length=1,
        max_length=10_000,
        description="Texto principal del evento.",
    )
    consumer: str | None = Field(
        default=None,
        max_length=128,
        description=(
            "Identificador del cliente final al que pertenece el log "
            "(ej. CUIT). Indexado: usalo para filtrar rápido por cliente."
        ),
    )
    occurred_at: datetime | None = Field(
        default=None,
        description=(
            "Cuándo ocurrió realmente el evento. Clave para cargas diferidas: "
            "un cliente sin internet lo manda con la fecha original aunque "
            "lo suba días después. Si se omite, solo queda created_at "
            "(momento de recepción en el servidor)."
        ),
    )
    data: dict | None = Field(
        default=None,
        description=(
            "Payload JSON libre con la estructura que tu app necesite. "
            "Se puede filtrar por contenido en GET /logs con el parámetro "
            '`data` (contención JSONB), ej. data={"sucursal": "Centro"}.'
        ),
    )


MAX_INGEST_TOTAL = 10_000


class IngestIn(BaseModel):
    """Lote de logs. La instancia destino la determina la API key.

    Sirve tanto para envío en vivo como para carga diferida (clientes
    offline que suben lo acumulado): cada log lleva su occurred_at real.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "logs": [
                    {
                        "type": "INFO",
                        "message": "Venta registrada",
                        "consumer": "20-12345678-9",
                        "data": {"sucursal": "Centro", "total": 1500.5},
                    }
                ],
            }
        }
    )

    logs: list[LogIn] = Field(
        min_length=1,
        max_length=MAX_INGEST_TOTAL,
        description=f"Eventos del lote (máximo {MAX_INGEST_TOTAL} por request).",
    )


class IngestOut(BaseModel):
    """Resultado de la ingesta."""

    accepted: int = Field(description="Cantidad de logs insertados.")


class LogOut(BaseModel):
    """Log devuelto por la consulta."""

    id: int = Field(description="Id del log; sirve como cursor (before_id).")
    instance: str = Field(description="Nombre de la instancia que lo emitió.")
    type: LogType = Field(description="Severidad del evento.")
    message: str = Field(description="Texto principal del evento.")
    consumer: str | None = Field(description="Cliente final (ej. CUIT), si se envió.")
    data: dict | None = Field(description="Payload JSON libre, si se envió.")
    occurred_at: datetime | None = Field(
        description="Cuándo ocurrió el evento según la app (puede ser null)."
    )
    created_at: datetime = Field(description="Cuándo lo recibió el servidor.")


class LogPage(BaseModel):
    """Página de logs con cursor para la siguiente."""

    items: list[LogOut] = Field(description="Logs de la página, del más nuevo al más viejo.")
    next_before_id: int | None = Field(
        description=(
            "Cursor: repetí la consulta con before_id=<este valor> para la "
            "página siguiente. null cuando no hay más resultados."
        )
    )
