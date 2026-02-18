import base64

from cryptography.fernet import Fernet

from backend.app.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    key = settings.encryption_key
    # Ensure key is valid Fernet key (32 url-safe base64-encoded bytes)
    if len(key) < 32:
        key = base64.urlsafe_b64encode(key.ljust(32, "0").encode()[:32]).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_value(value: str) -> str:
    f = _get_fernet()
    return f.encrypt(value.encode()).decode()


def decrypt_value(encrypted_value: str) -> str:
    f = _get_fernet()
    return f.decrypt(encrypted_value.encode()).decode()
