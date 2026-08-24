"""
Utilidades de seguridad: hashing de passwords, tokens de sesión y API keys.
Solo stdlib: scrypt para passwords, sha256 para API keys.
"""

import base64
import hashlib
import hmac
import secrets

# ponytail: parámetros scrypt fijos; si se cambian, versionar el formato del hash
_SCRYPT_PARAMS = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    """
    Hashea un password con scrypt y salt aleatorio.
    Args:
        password (str): Password en texto plano.
    Returns:
        str: Hash con formato "scrypt$<salt_b64>$<hash_b64>".
    """
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT_PARAMS)
    return (
        f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(derived).decode()}"
    )


def verify_password(password: str, stored: str) -> bool:
    """
    Verifica un password contra su hash almacenado.
    Args:
        password (str): Password en texto plano.
        stored (str): Hash almacenado por hash_password.
    Returns:
        bool: True si coincide.
    """
    try:
        _, salt_b64, derived_b64 = stored.split("$")
        derived = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt_b64), **_SCRYPT_PARAMS
        )
        return hmac.compare_digest(derived, base64.b64decode(derived_b64))
    except (ValueError, TypeError):
        return False


def new_session_token() -> str:
    """
    Genera un token de sesión opaco (se guarda en Redis).
    Returns:
        str: Token URL-safe.
    """
    return secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    """
    Hash determinístico de una API key para lookup en DB.
    Args:
        key (str): API key en texto plano.
    Returns:
        str: SHA-256 hex.
    """
    return hashlib.sha256(key.encode()).hexdigest()


def new_api_key() -> tuple[str, str, str]:
    """
    Genera una API key nueva.
    Returns:
        tuple[str, str, str]: (key en texto plano, prefix visible, hash sha256).
    """
    prefix = secrets.token_hex(4)
    key = f"lg_{prefix}_{secrets.token_urlsafe(32)}"
    return key, prefix, hash_api_key(key)
