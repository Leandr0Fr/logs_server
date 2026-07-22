"""
Tests para el servicio de health.
"""

from unittest.mock import AsyncMock

from src.services.health.health import get_health


async def test_get_health_retorna_version_y_services(mocker):
    """Mockea versión y servicios; verifica el payload de health."""
    mocker.patch(
        "src.services.health.health.get_version",
        new_callable=AsyncMock,
        return_value="1.0.0",
    )
    mocker.patch(
        "src.services.health.health.check_live_services",
        new_callable=AsyncMock,
        return_value={"database": True, "redis": True},
    )

    health = await get_health()

    assert health == {
        "version": "1.0.0",
        "services": {"database": True, "redis": True},
    }
