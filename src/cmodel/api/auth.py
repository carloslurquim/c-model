"""0600 token file and constant-time bearer comparison."""

from __future__ import annotations

import hmac
import os
import secrets
from pathlib import Path


def ensure_token(path: Path) -> str:
    """Create or read the API token with owner-only permissions."""
    if path.is_symlink():
        raise ValueError("API token path must not be a symlink")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    if not path.exists():
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(secrets.token_urlsafe(32))
    token = path.read_text(encoding="utf-8").strip()
    if path.stat().st_mode & 0o077:
        os.chmod(path, 0o600)
    return token


def authorized(header: str | None, token: str) -> bool:
    """Compare a bearer token in constant time."""
    if header is None or not header.startswith("Bearer "):
        return False
    supplied = header[7:]
    return hmac.compare_digest(supplied, token)
