"""CLI behavior grouped by domain."""

from __future__ import annotations

import asyncio
from pathlib import Path

from cmodel.api.auth import authorized, ensure_token


def test_api_requires_token_and_streams_sse(tmp_path: Path) -> None:
    from cmodel.api.server import ApiServer

    server = ApiServer(tmp_path / "api.token", port=0)

    async def scenario() -> None:
        status, _, _ = await server.route("GET", "/v1/health", {}, b"")
        assert status == 401
        headers = {"authorization": f"Bearer {server.token}"}
        status, content_type, body = await server.route("GET", "/v1/health", headers, b"")
        assert status == 200
        assert body["ok"]
        status, content_type, stream = await server.route(
            "POST", "/v1/ask", headers, b'{"prompt":"hi","stream":true}'
        )
        assert status == 200
        assert content_type == "text/event-stream"
        assert "data:" in stream.decode("utf-8")

    asyncio.run(scenario())


def test_api_token_file_permissions_and_auth(tmp_path: Path) -> None:
    token = ensure_token(tmp_path / "api.token")
    assert token
    assert (tmp_path / "api.token").stat().st_mode & 0o077 == 0
    assert ensure_token(tmp_path / "api.token") == token
    assert authorized("Bearer secret", "secret")
    assert not authorized("Bearer wrong", "secret")
    assert not authorized(None, "secret")


def test_api_token_rejects_symlink(tmp_path: Path) -> None:
    import pytest
    target = tmp_path / "target"
    target.write_text("secret", encoding="utf-8")
    link = tmp_path / "token"
    link.symlink_to(target)
    with pytest.raises(ValueError):
        ensure_token(link)
