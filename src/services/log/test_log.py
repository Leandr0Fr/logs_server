"""
Tests para el servicio de logs.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from src.enums.log import LogType
from src.schemas.log import IngestIn
from src.services.log.log import build_log_query, ingest_logs


def compile_sql(stmt) -> str:
    """Compila el statement a SQL de Postgres."""
    return str(stmt.compile(dialect=postgresql.dialect()))


def test_build_log_query_minima():
    """La query base filtra por app y pagina por id desc."""
    sql = compile_sql(build_log_query(app_id=1))
    assert "appinstance.app_id" in sql
    assert "ORDER BY log.id DESC" in sql
    assert "LIMIT" in sql


def test_build_log_query_con_filtros():
    """Cada filtro agrega su cláusula (incluye JSONB @> y cursor)."""
    sql = compile_sql(
        build_log_query(
            app_id=1,
            instance="production",
            instance_id=7,
            log_type=LogType.ERROR,
            consumer="20-12345678-9",
            data={"sucursal": "Centro"},
            before_id=500,
        )
    )
    assert "appinstance.name" in sql
    assert "log.instance_id" in sql
    assert "log.type" in sql
    assert "log.consumer" in sql
    assert "@>" in sql
    assert "log.id <" in sql


def test_build_log_query_limit_acotado():
    """El limit nunca supera el máximo de página."""
    stmt = build_log_query(app_id=1, limit=99999)
    assert stmt._limit == 1000


async def test_ingest_logs_bulk():
    """Inserta el lote completo en la instancia de la key: un INSERT, un commit."""
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    payload = IngestIn(
        logs=[
            {"type": "INFO", "message": "ok"},
            {"type": "ERROR", "message": "boom", "data": {"cuit": "20-1-9"}},
        ],
    )

    accepted = await ingest_logs(session, 7, payload.logs)

    assert accepted == 2
    rows = session.execute.call_args.args[1]
    assert all(r["instance_id"] == 7 for r in rows)
    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()


def test_ingest_in_tope_total():
    """IngestIn rechaza más de 10.000 logs por request."""
    log = {"type": "INFO", "message": "x"}
    IngestIn(logs=[log] * 10_000)  # 10.000 exactos: válido
    with pytest.raises(ValidationError):
        IngestIn(logs=[log] * 10_001)  # excede
