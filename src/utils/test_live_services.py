"""Tests para la verificación de servicios vivos."""

from unittest.mock import AsyncMock, MagicMock, PropertyMock

from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from src.cache.redis import RedisCache
from src.utils.live_services import (
    check_live_services,
    is_database_alive,
    is_redis_alive,
)


def _mock_engine_connect(mocker, *, run_sync_return=True, side_effect=None):
    """Arma el async context manager de async_engine.connect."""
    if side_effect is not None:
        mocker.patch(
            "src.utils.live_services.async_engine.connect",
            side_effect=side_effect,
        )
        return None

    mock_conn = AsyncMock()
    mock_conn.run_sync = AsyncMock(return_value=run_sync_return)
    mock_connect = MagicMock()
    mock_connect.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_connect.return_value.__aexit__ = AsyncMock(return_value=None)
    mocker.patch("src.utils.live_services.async_engine.connect", mock_connect)
    return mock_conn


async def test_is_database_alive_ok(mocker):
    """Mockea el ping de Postgres y verifica True."""
    mock_conn = _mock_engine_connect(mocker, run_sync_return=True)

    assert await is_database_alive() is True
    mock_conn.run_sync.assert_awaited_once()


async def test_is_database_alive_ping_falso(mocker):
    """Si do_ping retorna False, la DB no está viva."""
    _mock_engine_connect(mocker, run_sync_return=False)

    assert await is_database_alive() is False


async def test_is_database_alive_error_sqlalchemy(mocker):
    """Si falla SQLAlchemy, retorna False."""
    _mock_engine_connect(mocker, side_effect=SQLAlchemyError("db down"))

    assert await is_database_alive() is False


async def test_is_database_alive_error_os(mocker):
    """Si falla la red/OS, retorna False."""
    _mock_engine_connect(mocker, side_effect=OSError("network"))

    assert await is_database_alive() is False


async def test_is_redis_alive_ok(mocker):
    """Mockea PING de Redis y verifica True."""
    mock_client = AsyncMock()
    mock_client.ping = AsyncMock(return_value=True)
    mocker.patch.object(
        RedisCache,
        "client",
        new_callable=PropertyMock,
        return_value=mock_client,
    )

    assert await is_redis_alive() is True
    mock_client.ping.assert_awaited_once()


async def test_is_redis_alive_error_redis(mocker):
    """Si RedisError en PING, retorna False."""
    mock_client = AsyncMock()
    mock_client.ping = AsyncMock(side_effect=RedisError("redis down"))
    mocker.patch.object(
        RedisCache,
        "client",
        new_callable=PropertyMock,
        return_value=mock_client,
    )

    assert await is_redis_alive() is False


async def test_is_redis_alive_no_inicializado(mocker):
    """Si el cliente no está inicializado, retorna False."""
    mocker.patch.object(
        RedisCache,
        "client",
        new_callable=PropertyMock,
        side_effect=RuntimeError("Redis no inicializado"),
    )

    assert await is_redis_alive() is False


async def test_check_live_services(mocker):
    """Agrega el estado de database y redis."""
    mocker.patch(
        "src.utils.live_services.is_database_alive",
        new_callable=AsyncMock,
        return_value=True,
    )
    mocker.patch(
        "src.utils.live_services.is_redis_alive",
        new_callable=AsyncMock,
        return_value=False,
    )

    assert await check_live_services() == {"database": True, "redis": False}
