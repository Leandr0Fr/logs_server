"""Tests para la verificación de servicios vivos."""

from unittest.mock import AsyncMock, MagicMock, PropertyMock

from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from src.utils.live_services import (
    check_live_services,
    is_database_alive,
    is_redis_alive,
)


def _mock_async_engine(mocker, *, connect_return=None, connect_side_effect=None):
    """Reemplaza async_engine entero: .connect del AsyncEngine real es read-only."""
    mock_engine = MagicMock()
    if connect_side_effect is not None:
        mock_engine.connect.side_effect = connect_side_effect
    else:
        mock_engine.connect.return_value = connect_return
    mocker.patch("src.utils.live_services.async_engine", mock_engine)
    return mock_engine


async def test_is_database_alive_ok(mocker):
    """Mockea el ping de Postgres y verifica True."""
    mock_conn = AsyncMock()
    mock_conn.run_sync = AsyncMock(return_value=True)
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_conn
    mock_cm.__aexit__.return_value = None
    _mock_async_engine(mocker, connect_return=mock_cm)

    assert await is_database_alive() is True
    mock_conn.run_sync.assert_awaited_once()


async def test_is_database_alive_ping_falso(mocker):
    """Si do_ping retorna False, la DB no está viva."""
    mock_conn = AsyncMock()
    mock_conn.run_sync = AsyncMock(return_value=False)
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_conn
    mock_cm.__aexit__.return_value = None
    _mock_async_engine(mocker, connect_return=mock_cm)

    assert await is_database_alive() is False


async def test_is_database_alive_error_sqlalchemy(mocker):
    """Si falla SQLAlchemy, retorna False."""
    _mock_async_engine(mocker, connect_side_effect=SQLAlchemyError("db down"))

    assert await is_database_alive() is False


async def test_is_database_alive_error_os(mocker):
    """Si falla la red/OS, retorna False."""
    _mock_async_engine(mocker, connect_side_effect=OSError("network"))

    assert await is_database_alive() is False


async def test_is_redis_alive_ok(mocker):
    """Mockea PING de Redis y verifica True."""
    mock_redis = MagicMock()
    mock_redis.client.ping = AsyncMock(return_value=True)
    mocker.patch("src.utils.live_services.redis_cache", mock_redis)

    assert await is_redis_alive() is True
    mock_redis.client.ping.assert_awaited_once()


async def test_is_redis_alive_error_redis(mocker):
    """Si RedisError en PING, retorna False."""
    mock_redis = MagicMock()
    mock_redis.client.ping = AsyncMock(side_effect=RedisError("redis down"))
    mocker.patch("src.utils.live_services.redis_cache", mock_redis)

    assert await is_redis_alive() is False


async def test_is_redis_alive_no_inicializado(mocker):
    """Si el cliente no está inicializado, retorna False."""
    mock_redis = MagicMock()
    type(mock_redis).client = PropertyMock(
        side_effect=RuntimeError("Redis no inicializado")
    )
    mocker.patch("src.utils.live_services.redis_cache", mock_redis)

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
