"""
Roles dentro de un proyecto (catálogo para seed y comparaciones).
La fuente de verdad en DB es la tabla projectrole.
"""

from enum import Enum, unique


@unique
class ProjectRoleName(Enum):
    """
    Permisos a nivel de proyecto.

    OWNER = Dueño; gestiona miembros.
    EDITOR = Edición amplia del proyecto.
    WRITER = Puede escribir (p. ej. logs / keys según política).
    READER = Solo lectura.
    """

    OWNER = "OWNER"
    EDITOR = "EDITOR"
    WRITER = "WRITER"
    READER = "READER"
