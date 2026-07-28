"""
Tests para el controlador de health.
"""

from unittest.mock import AsyncMock

from src.controller.health.health import health


async def test_get_health_controlller(mocker):
    """Mockea el controllador de health y verifica el payload de health."""
    mocker.patch(
        "src.controller.health.health.get_health",
        new_callable=AsyncMock,
        return_value={"version": "1.0.0", "services": {"database": True, "redis": True}},
    )
    response = await health()
    assert response == {"version": "1.0.0", "services": {"database": True, "redis": True}}
