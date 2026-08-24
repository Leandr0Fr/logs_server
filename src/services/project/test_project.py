"""
Tests para el servicio de proyectos.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from src.services.project.project import CAN_INVITE, ensure_project_role


def make_session(roles: list[str]) -> MagicMock:
    """Sesión mockeada cuyo exec devuelve los roles dados."""
    result = MagicMock()
    result.all.return_value = roles
    session = MagicMock()
    session.exec = AsyncMock(return_value=result)
    return session


async def test_no_miembro_404():
    """Sin membresía el proyecto no se revela: 404."""
    with pytest.raises(HTTPException) as exc:
        await ensure_project_role(make_session([]), 1, 1)
    assert exc.value.status_code == 404


async def test_sin_rol_suficiente_403():
    """Miembro sin el rol requerido: 403."""
    with pytest.raises(HTTPException) as exc:
        await ensure_project_role(make_session(["READER"]), 1, 1, CAN_INVITE)
    assert exc.value.status_code == 403


async def test_con_rol_ok():
    """Miembro con rol permitido pasa y devuelve sus roles."""
    roles = await ensure_project_role(make_session(["OWNER"]), 1, 1, CAN_INVITE)
    assert roles == {"OWNER"}


async def test_cualquier_miembro_ok():
    """Sin allowed, alcanza con ser miembro."""
    roles = await ensure_project_role(make_session(["READER"]), 1, 1)
    assert roles == {"READER"}
