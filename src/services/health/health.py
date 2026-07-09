"""
Modulo de verificación de estado de la aplicación.
"""

from src.utils.version import get_version


async def get_health() -> dict:
    """
    Obtiene la versión de la aplicación.
    Args:
        None
    Returns:
        dict: El estado de la aplicación.
    """
    return {
        "version": await get_version(),
        "status": "healthy",
    }
