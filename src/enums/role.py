"""
Roles de plataforma (catálogo para seed y comparaciones en código).
La fuente de verdad en DB es la tabla role.
"""

from enum import Enum, unique


@unique
class PlatformRole(Enum):
    """
    Roles globales del sistema.

    GOD = Administrador de plataforma; crea usuarios.
    DEV = Desarrollador; gestiona proyectos y apps.
    USER = Consumidor futuro; verá solo sus logs.
    """

    GOD = "GOD"
    DEV = "DEV"
    USER = "USER"
