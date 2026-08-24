"""
Schemas de ingesta y consulta de logs.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


class IngestIn(BaseModel):
    """Lote de logs de una instancia (la instancia se auto-crea)."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "instance": "cliente-acme",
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

    instance: str = Field(
        min_length=1,
        max_length=128,
        description=(
            "Nombre de la instancia que emite los logs (ej. un cliente, "
            "una sucursal o un entorno). Se crea sola si no existe."
        ),
    )
    logs: list[LogIn] = Field(
        min_length=1,
        max_length=1000,
        description="Eventos del lote (máximo 1000 por request).",
    )


MAX_BATCH_TOTAL = 10_000


class BatchIn(BaseModel):
    """Carga diferida (clientes offline): varios grupos instancia+logs juntos."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "batches": [
                    {
                        "instance": "cliente-acme",
                        "logs": [
                            {
                                "type": "INFO",
                                "message": "Venta offline",
                                "occurred_at": "2026-08-20T10:00:00Z",
                            }
                        ],
                    },
                    {
                        "instance": "cliente-otro",
                        "logs": [
                            {
                                "type": "ERROR",
                                "message": "Sin conexión al validar stock",
                                "occurred_at": "2026-08-21T09:30:00Z",
                            }
                        ],
                    },
                ]
            }
        }
    )

    batches: list[IngestIn] = Field(
        min_length=1,
        max_length=100,
        description=(
            "Grupos instancia+logs acumulados. Máximo 100 grupos y "
            f"{MAX_BATCH_TOTAL} logs en total por request."
        ),
    )

    @model_validator(mode="after")
    def check_total(self) -> "BatchIn":
        """Acota el total de logs del request."""
        total = sum(len(batch.logs) for batch in self.batches)
        if total > MAX_BATCH_TOTAL:
            raise ValueError(f"Máximo {MAX_BATCH_TOTAL} logs por request ({total} recibidos)")
        return self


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
