"""
Módulo para definir las rutas de los archivos del proyecto.
"""

import pathlib

PATH_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PATH_VERSION = PATH_ROOT / "version"
SRC_DIR = PATH_ROOT / "src"
LOG_FILE = PATH_ROOT / "logs" / "app.log"
