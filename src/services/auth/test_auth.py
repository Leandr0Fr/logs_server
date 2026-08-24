"""
Tests para el servicio de auth.
"""

from unittest.mock import AsyncMock, MagicMock

import fakeredis.aioredis
import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from src.cache.redis import redis_cache
from src.database.models import Credential, Role, User
from src.dependencies.auth import SESSION_KEY
from src.services.auth.auth import login, logout, register
from src.utils.security import hash_password


@pytest.fixture
def fake_redis(mocker):
    """Reemplaza el cliente Redis por uno falso en memoria."""
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    mocker.patch.object(redis_cache, "_client", client)
    return client


def make_session(exec_results: list) -> MagicMock:
    """Sesión de DB mockeada; cada exec devuelve el siguiente resultado."""
    session = MagicMock()
    session.exec = AsyncMock(side_effect=exec_results)
    session.execute = AsyncMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


def result_with(first=None, all_=None) -> MagicMock:
    """Resultado de exec con .first() y .all() fijos."""
    result = MagicMock()
    result.first.return_value = first
    result.all.return_value = all_ or []
    return result


async def test_login_ok(fake_redis):
    """Con credenciales válidas crea la sesión en Redis."""
    user = User(id=1, username="leandro")
    cred = Credential(id=1, user_id=1, hashed_password=hash_password("secreto123"))
    session = make_session(
        [result_with(first=(user, cred)), result_with(all_=["DEV"])]
    )

    token = await login(session, "leandro", "secreto123")

    assert await fake_redis.get(SESSION_KEY.format(token=token)) is not None


async def test_login_password_incorrecto(fake_redis):
    """Password incorrecto devuelve 401."""
    user = User(id=1, username="leandro")
    cred = Credential(id=1, user_id=1, hashed_password=hash_password("secreto123"))
    session = make_session([result_with(first=(user, cred))])

    with pytest.raises(HTTPException) as exc:
        await login(session, "leandro", "otro")
    assert exc.value.status_code == 401


async def test_login_usuario_inexistente(fake_redis):
    """Usuario inexistente devuelve 401."""
    session = make_session([result_with(first=None)])

    with pytest.raises(HTTPException) as exc:
        await login(session, "nadie", "x")
    assert exc.value.status_code == 401


async def test_register_username_duplicado():
    """Un username repetido devuelve 409."""
    session = make_session([result_with(first=Role(id=2, name="DEV"))])
    session.flush = AsyncMock(side_effect=IntegrityError("stmt", {}, Exception()))

    with pytest.raises(HTTPException) as exc:
        await register(session, "repetido", "secreto123")
    assert exc.value.status_code == 409


async def test_logout_borra_sesion(fake_redis):
    """Logout elimina la clave de sesión."""
    await fake_redis.set(SESSION_KEY.format(token="tok"), "{}")
    await logout("tok")
    assert await fake_redis.get(SESSION_KEY.format(token="tok")) is None
