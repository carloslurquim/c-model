"""NO_PROXY handling tests."""

from __future__ import annotations

import pytest

from cml.llm.client import ensure_no_proxy


def test_ensure_no_proxy_preserves_existing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", "example.com")
    monkeypatch.delenv("no_proxy", raising=False)
    ensure_no_proxy()
    assert os_values() == "example.com,localhost,127.0.0.1,::1"


def test_ensure_no_proxy_adds_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.setenv("no_proxy", "localhost,example.org")
    ensure_no_proxy()
    assert "example.org" in os_values()
    assert "127.0.0.1" in os_values()
    assert "::1" in os_values()


def test_ensure_no_proxy_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    ensure_no_proxy()
    first = os_values()
    ensure_no_proxy()
    assert os_values() == first


def os_values() -> str:
    """Return the active NO_PROXY value."""
    import os

    return os.environ["NO_PROXY"]
