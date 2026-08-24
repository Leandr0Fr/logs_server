"""
Tests para las utilidades de seguridad.
"""

from src.utils.security import (
    hash_api_key,
    hash_password,
    new_api_key,
    new_session_token,
    verify_password,
)


def test_password_roundtrip():
    """El password correcto verifica y el incorrecto no."""
    stored = hash_password("secreto123")
    assert stored.startswith("scrypt$")
    assert verify_password("secreto123", stored)
    assert not verify_password("otro", stored)


def test_verify_password_hash_corrupto():
    """Un hash malformado no rompe, devuelve False."""
    assert not verify_password("x", "basura-sin-formato")


def test_new_api_key():
    """La key tiene prefix visible y su hash coincide con hash_api_key."""
    key, prefix, key_hash = new_api_key()
    assert key.startswith(f"lg_{prefix}_")
    assert hash_api_key(key) == key_hash


def test_tokens_unicos():
    """Los tokens de sesión no se repiten."""
    assert new_session_token() != new_session_token()
