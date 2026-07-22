"""
Modulo de verificación de estado de la aplicación.
"""

from src.utils.live_services import check_live_services
from src.utils.version import get_version


async def get_health() -> dict:
    """
    Obtiene la versión y el estado de los servicios de la aplicación.
    Args:
        None
    Returns:
        dict: El estado de la aplicación.
    """
    return {
        "version": await get_version(),
        "services": await check_live_services(),
    }
