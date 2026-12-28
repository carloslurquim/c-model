"""0600 token file and constant-time bearer comparison."""

from __future__ import annotations

import hmac
import os
import re
import secrets
import stat
from pathlib import Path

_GENERATED_TOKEN = re.compile(r"[A-Za-z0-9_-]{32,}")


def _regular(value: str) -> bool:
    return _GENERATED_TOKEN.fullmatch(value) is not None


def _usable(value: str) -> bool:
    return bool(value) and not any(character.isspace() for character in value)


def ensure_token(path: Path) -> str:
    """Create or read the API token with owner-only permissions."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        raise ValueError("API token directory must be a real directory") from exc
    try:
        parent_stat = os.fstat(parent)
        if parent_stat.st_uid != os.geteuid():
            raise ValueError("API token directory is not owned by the current user")
        os.fchmod(parent, 0o700)
        try:
            descriptor = os.open(
                path.name,
                os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=parent,
            )
        except FileNotFoundError:
            token = secrets.token_urlsafe(32)
            descriptor = os.open(
                path.name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=parent,
            )
            with os.fdopen(descriptor, "w", encoding="ascii") as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(token)
            return token
        except OSError as exc:
            raise ValueError("API token path must not be a symlink") from exc
        try:
            stream = os.fdopen(descriptor, "r+", encoding="utf-8")
        except OSError:
            os.close(descriptor)
            raise
        with stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                raise ValueError("API token must be a regular file owned by the current user")
            if info.st_mode & 0o077:
                os.fchmod(stream.fileno(), 0o600)
            contents = stream.read(4097)
            token = contents.strip()
            if len(contents) > 4096 or not _regular(token):
                token = secrets.token_urlsafe(32)
                stream.seek(0)
                stream.truncate(0)
                stream.write(token)
                stream.flush()
                os.fsync(stream.fileno())
            return token
    finally:
        os.close(parent)


def authorized(header: str | None, token: str) -> bool:
    """Compare a bearer token in constant time."""
    if header is None or not header.startswith("Bearer ") or not _usable(token):
        return False
    supplied = header[7:]
    return _usable(supplied) and hmac.compare_digest(supplied, token)
