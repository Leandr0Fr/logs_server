"""
Módulo para definir las rutas de los archivos del proyecto.
"""

import pathlib

PATH_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PATH_VERSION = PATH_ROOT / "version"
