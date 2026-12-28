"""API token generation and validation regression tests."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from cmodel.api.auth import authorized, ensure_token


def test_empty_and_malformed_tokens_are_regenerated(tmp_path: Path) -> None:
    path = tmp_path / "token"
    for invalid in ("", "short", "token with spaces", "short\n"):
        path.write_text(invalid, encoding="utf-8")
        token = ensure_token(path)
        assert len(token) >= 32
        assert token == path.read_text(encoding="utf-8")
        assert authorized(f"Bearer {invalid.strip()}", token) is False
        assert authorized(f"Bearer {token}", token) is True


def test_valid_token_is_preserved_and_permissions_corrected(tmp_path: Path) -> None:
    path = tmp_path / "token"
    original = "A" * 43
    path.write_text(original, encoding="utf-8")
    path.chmod(0o644)
    assert ensure_token(path) == original
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_token_rejects_symlink_and_foreign_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "token"
    target = tmp_path / "elsewhere"
    target.write_text("A" * 43, encoding="utf-8")
    path.symlink_to(target)
    with pytest.raises(ValueError, match="symlink"):
        ensure_token(path)
    path.unlink()
    path.write_text("A" * 43, encoding="utf-8")
    monkeypatch.setattr(os, "geteuid", lambda: 12345)
    with pytest.raises(ValueError, match="owned"):
        ensure_token(path)


def test_authorized_fails_closed_for_invalid_tokens() -> None:
    assert authorized(None, "A" * 43) is False
    assert authorized("Basic " + "A" * 43, "A" * 43) is False
    assert authorized("Bearer ", "A" * 43) is False
    assert authorized("Bearer " + "A" * 43, "") is False
    assert authorized("Bearer " + "A" * 43, "token with spaces") is False
    assert authorized("Bearer café", "café") is False
    assert authorized("Bearer a\x00b", "a\x00b") is False
