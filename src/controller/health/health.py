"""
Controlador del endpoint de health.
"""

from fastapi import APIRouter, status

from src.services.health.health import get_health

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    status_code=status.HTTP_200_OK,
    summary="Verifica el estado de la aplicación",
)
async def health() -> dict:
    """
    Responde el estado de salud de la aplicación.
    Returns:
        dict: Versión y estado de la aplicación.
    """
    return await get_health()
