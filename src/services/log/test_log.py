"""
Tests para el servicio de logs.
"""

from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from sqlalchemy.dialects import postgresql

from src.cache.redis import redis_cache
from src.enums.log import LogType
from src.schemas.log import BatchIn, IngestIn
from src.services.log.log import (
    INSTANCE_CACHE_KEY,
    build_log_query,
    ingest_batches,
    ingest_logs,
    resolve_instance_id,
)


@pytest.fixture
def fake_redis(mocker):
    """Reemplaza el cliente Redis por uno falso en memoria."""
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    mocker.patch.object(redis_cache, "_client", client)
    return client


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
            instance="sucursal-1",
            log_type=LogType.ERROR,
            consumer="20-12345678-9",
            data={"sucursal": "Centro"},
            before_id=500,
        )
    )
    assert "appinstance.name" in sql
    assert "log.type" in sql
    assert "log.consumer" in sql
    assert "@>" in sql
    assert "log.id <" in sql


def test_build_log_query_limit_acotado():
    """El limit nunca supera el máximo de página."""
    sql = compile_sql(build_log_query(app_id=1, limit=99999))
    assert "LIMIT" in sql  # el valor va como parámetro; validamos el tope abajo
    stmt = build_log_query(app_id=1, limit=99999)
    assert stmt._limit == 1000


async def test_ingest_logs_bulk(fake_redis):
    """Inserta el lote completo usando la instancia cacheada."""
    await fake_redis.set(INSTANCE_CACHE_KEY.format(app_id=1, name="prod"), 7)
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    payload = IngestIn(
        instance="prod",
        logs=[
            {"type": "INFO", "message": "ok"},
            {"type": "ERROR", "message": "boom", "data": {"cuit": "20-1-9"}},
        ],
    )

    accepted = await ingest_logs(session, 1, payload)

    assert accepted == 2
    rows = session.execute.call_args.args[1]
    assert all(r["instance_id"] == 7 for r in rows)
    session.commit.assert_awaited_once()


async def test_ingest_batches_multi_instancia(fake_redis):
    """Un solo INSERT y un solo commit para varios grupos de instancias."""
    await fake_redis.set(INSTANCE_CACHE_KEY.format(app_id=1, name="suc-a"), 7)
    await fake_redis.set(INSTANCE_CACHE_KEY.format(app_id=1, name="suc-b"), 8)
    session = MagicMock()
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    batches = [
        IngestIn(instance="suc-a", logs=[{"type": "INFO", "message": "a"}]),
        IngestIn(instance="suc-b", logs=[{"type": "ERROR", "message": "b"}]),
        IngestIn(instance="suc-a", logs=[{"type": "INFO", "message": "c"}]),
    ]

    accepted = await ingest_batches(session, 1, batches)

    assert accepted == 3
    rows = session.execute.call_args.args[1]
    assert [r["instance_id"] for r in rows] == [7, 8, 7]
    session.execute.assert_awaited_once()
    session.commit.assert_awaited_once()


async def test_resolve_instance_commit_antes_de_cachear(fake_redis):
    """Al crear una instancia, el commit ocurre antes de cachear el id.

    Si el id llega al cache sin commit, otro worker puede insertar logs
    contra una instancia que todavía no existe (FK error).
    """
    orden = []
    lookups = [MagicMock(), MagicMock()]
    lookups[0].first.return_value = None  # no existe: hay que crearla
    lookups[1].first.return_value = 42  # re-lookup post-commit
    session = MagicMock()
    session.exec = AsyncMock(side_effect=lookups)
    session.execute = AsyncMock()
    session.commit = AsyncMock(side_effect=lambda: orden.append("commit"))
    real_setex = fake_redis.setex

    async def spy_setex(*args, **kwargs):
        orden.append("cache")
        return await real_setex(*args, **kwargs)

    fake_redis.setex = spy_setex

    instance_id = await resolve_instance_id(session, 1, "nueva")

    assert instance_id == 42
    assert orden == ["commit", "cache"]
    assert await fake_redis.get(INSTANCE_CACHE_KEY.format(app_id=1, name="nueva")) == "42"


def test_batch_in_tope_total():
    """BatchIn rechaza más de 10.000 logs en total."""
    log = {"type": "INFO", "message": "x"}
    grupo = {"instance": "i", "logs": [log] * 1000}
    BatchIn(batches=[grupo] * 10)  # 10.000 exactos: válido
    with pytest.raises(ValueError):
        BatchIn(batches=[grupo] * 11)  # 11.000: excede
