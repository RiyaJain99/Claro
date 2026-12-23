"""
SECURITY - one app secret, used for two things:

1. Signing the session cookie (Starlette SessionMiddleware), so a visitor
   can't edit the cookie to become another user.
2. Encrypting each user's Google OAuth token in the database (Fernet,
   AES-128-CBC + HMAC), so a leaked database doesn't leak Gmail access.

Set SECRET_KEY in production. Locally, a random key is created once and
kept in backend/.secret_key (gitignored) so restarts don't log you out.
"""

import base64
import hashlib
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.config import BASE_DIR

_KEY_FILE = BASE_DIR / ".secret_key"


def _load_secret() -> str:
    env = os.environ.get("SECRET_KEY", "").strip()
    if env:
        return env
    if _KEY_FILE.exists():
        return _KEY_FILE.read_text().strip()
    key = secrets.token_urlsafe(48)
    _KEY_FILE.write_text(key)
    try:
        _KEY_FILE.chmod(0o600)
    except OSError:
        pass
    print("[Security] SECRET_KEY not set; created backend/.secret_key for local use.")
    return key


SECRET_KEY = _load_secret()


def _derive(purpose: str) -> bytes:
    """Separate keys per purpose, so the cookie key and the token key differ."""
    return hashlib.sha256(f"{purpose}:{SECRET_KEY}".encode()).digest()


SESSION_SIGNING_KEY = base64.urlsafe_b64encode(_derive("session")).decode()
_fernet = Fernet(base64.urlsafe_b64encode(_derive("google-token")))


def encrypt_token(token_json: str) -> str:
    return _fernet.encrypt(token_json.encode()).decode()


def decrypt_token(token_encrypted: str) -> str:
    """Raises ValueError if the token can't be read (e.g. SECRET_KEY changed)."""
    try:
        return _fernet.decrypt(token_encrypted.encode()).decode()
    except (InvalidToken, ValueError) as e:
        raise ValueError("Stored Google token can't be decrypted; the user must sign in again.") from e


def cookies_secure() -> bool:
    """Send the session cookie over HTTPS only, whenever the app is served over HTTPS."""
    from app.config import REDIRECT_URI
    flag = os.environ.get("COOKIE_SECURE", "").lower()
    if flag in ("1", "true", "yes"):
        return True
    if flag in ("0", "false", "no"):
        return False
    return REDIRECT_URI.startswith("https://")
