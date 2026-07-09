"""Tests para la utilidad de versión."""

from unittest.mock import mock_open

from src.constants.path import PATH_VERSION
from src.utils.version import get_version, get_version_sync


def test_get_version_sync(mocker):
    """Mockea open y verifica que se lee el archivo y se hace strip."""
    mocked_open = mocker.patch("builtins.open", mock_open(read_data="  1.2.3\n"))

    version = get_version_sync()

    assert version == "1.2.3"
    mocked_open.assert_called_once_with(PATH_VERSION, encoding="utf-8")


async def test_get_version(mocker):
    """Mockea open y verifica la lectura async del archivo."""
    mocked_open = mocker.patch("builtins.open", mock_open(read_data="  2.0.0\n"))

    version = await get_version()

    assert version == "2.0.0"
    mocked_open.assert_called_once_with(PATH_VERSION, encoding="utf-8")
