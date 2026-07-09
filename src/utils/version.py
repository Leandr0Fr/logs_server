"""
Modulo para obtener la versión del proyecto.
"""

from src.constants.path import PATH_VERSION


def get_version_sync() -> str:
    """
    Obtiene la versión del proyecto de forma síncrona.
    Args:
        None
    Returns:
        str: La versión del proyecto.
    """
    with open(PATH_VERSION, encoding="utf-8") as f:
        return f.read().strip()


async def get_version() -> str:
    """
    Obtiene la versión del proyecto.
    Args:
        None
    Returns:
        str: La versión del proyecto.
    """
    with open(PATH_VERSION, encoding="utf-8") as f:
        return f.read().strip()
