"""
Tests para las dependencias de autenticación y rate limit.
"""

from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from fastapi import HTTPException

from src.cache.redis import redis_cache
from src.database.models import ApiKey
from src.dependencies.auth import (
    APIKEY_CACHE_KEY,
    get_ingest_instance_id,
    get_query_identity,
)
from src.dependencies.rate_limit import check_rate
from src.enums.api_key import ApiKeyScope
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


def make_key(scope: ApiKeyScope, raw: str = "lg_x_1") -> ApiKey:
    """ApiKey de prueba para el hash de `raw`."""
    return ApiKey(
        id=1, key_hash=hash_api_key(raw), prefix="x", scope=scope, instance_id=9, user_id=1
    )


async def test_key_valida_cachea_instance_id_y_scope(fake_redis):
    """La primera resolución consulta DB y cachea instance_id + scope."""
    session = make_session(make_key(ApiKeyScope.WRITE))

    assert await get_ingest_instance_id("lg_x_1", session) == 9
    cached = await fake_redis.get(APIKEY_CACHE_KEY.format(key_hash=hash_api_key("lg_x_1")))
    assert cached == "9:WRITE"

    # Segunda vez: sale del cache, sin tocar la DB.
    session.exec.reset_mock()
    assert await get_ingest_instance_id("lg_x_1", session) == 9
    session.exec.assert_not_awaited()


async def test_key_invalida_cache_negativo(fake_redis):
    """Una key inválida se cachea en negativo: la DB se consulta una sola vez."""
    session = make_session(None)

    with pytest.raises(HTTPException) as exc:
        await get_ingest_instance_id("lg_fake", session)
    assert exc.value.status_code == 401
    session.exec.assert_awaited_once()

    with pytest.raises(HTTPException):
        await get_ingest_instance_id("lg_fake", session)
    session.exec.assert_awaited_once()  # sigue en 1: no volvió a la DB


async def test_key_read_no_puede_escribir(fake_redis):
    """Una key robada de solo lectura no puede inyectar logs: 403."""
    with pytest.raises(HTTPException) as exc:
        await get_ingest_instance_id("lg_x_1", make_session(make_key(ApiKeyScope.READ)))
    assert exc.value.status_code == 403


async def test_key_write_no_puede_leer(fake_redis):
    """Una key robada de solo escritura no puede leer logs: 403."""
    request = MagicMock()
    with pytest.raises(HTTPException) as exc:
        await get_query_identity(
            request, "lg_x_1", make_session(make_key(ApiKeyScope.WRITE))
        )
    assert exc.value.status_code == 403


async def test_key_read_puede_leer(fake_redis):
    """Una key READ resuelve la identidad de consulta con su instancia."""
    identity = await get_query_identity(
        MagicMock(), "lg_x_1", make_session(make_key(ApiKeyScope.READ))
    )
    assert identity == {"key_instance_id": 9}


async def test_rate_limit_429(fake_redis):
    """Al superar el límite por ventana devuelve 429."""
    for _ in range(3):
        await check_rate("test:1", 3)
    with pytest.raises(HTTPException) as exc:
        await check_rate("test:1", 3)
    assert exc.value.status_code == 429
    # Otro bucket no se ve afectado.
    await check_rate("test:2", 3)
