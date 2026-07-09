"""
Tests para el servicio de health
"""

from unittest.mock import AsyncMock

from src.services.health.health import get_health


async def test_get_health_retorna_version_y_status(mocker):
    """Mockea get_version y verifica que se retorna la versión y el estado."""
    mocker.patch(
        "src.services.health.health.get_version",
        new_callable=AsyncMock,
        return_value="1.0.0",
    )

    health = await get_health()

    assert health == {"version": "1.0.0", "status": "healthy"}
