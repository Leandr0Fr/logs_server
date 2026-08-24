"""
Tests para las dependencias de autenticación.
"""

from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from fastapi import HTTPException

from src.cache.redis import redis_cache
from src.database.models import ApiKey
from src.dependencies.auth import APIKEY_CACHE_KEY, get_ingest_app_id
from src.utils.security import hash_api_key


@pytest.fixture
def fake_redis(mocker):
    """Reemplaza el cliente Redis por uno falso en memoria."""
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    mocker.patch.object(redis_cache, "_client", client)
    return client


def make_session(first) -> MagicMock:
    """Sesión mockeada cuyo exec().first() devuelve lo dado."""
    result = MagicMock()
    result.first.return_value = first
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    return session


async def test_key_valida_cachea_app_id(fake_redis):
    """La primera resolución consulta DB y cachea el app_id."""
    api_key = ApiKey(id=1, key_hash=hash_api_key("lg_x_1"), prefix="x", app_id=9, user_id=1)
    session = make_session(api_key)

    assert await get_ingest_app_id("lg_x_1", session) == 9
    cached = await fake_redis.get(APIKEY_CACHE_KEY.format(key_hash=hash_api_key("lg_x_1")))
    assert cached == "9"

    # Segunda vez: sale del cache, sin tocar la DB.
    session.exec.reset_mock()
    assert await get_ingest_app_id("lg_x_1", session) == 9
    session.exec.assert_not_awaited()


async def test_key_invalida_cache_negativo(fake_redis):
    """Una key inválida se cachea en negativo: la DB se consulta una sola vez."""
    session = make_session(None)

    with pytest.raises(HTTPException) as exc:
        await get_ingest_app_id("lg_fake", session)
    assert exc.value.status_code == 401
    session.exec.assert_awaited_once()

    with pytest.raises(HTTPException):
        await get_ingest_app_id("lg_fake", session)
    session.exec.assert_awaited_once()  # sigue en 1: no volvió a la DB
