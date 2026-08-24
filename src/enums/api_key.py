"""
Scopes de las API keys.
"""

from enum import Enum, unique


@unique
class ApiKeyScope(Enum):
    """
    Permiso de una API key sobre los logs de su app.

    WRITE = Solo ingesta. Si la roban, no pueden leer logs.
    READ = Solo consulta. Si la roban, no pueden inyectar logs.
    READ_WRITE = Ambas cosas (para integraciones que lo necesiten).
    """

    READ = "READ"
    WRITE = "WRITE"
    READ_WRITE = "READ_WRITE"


WRITE_SCOPES = {ApiKeyScope.WRITE, ApiKeyScope.READ_WRITE}
READ_SCOPES = {ApiKeyScope.READ, ApiKeyScope.READ_WRITE}
