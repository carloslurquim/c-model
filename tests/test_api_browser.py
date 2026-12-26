"""Experimental API framing and binary CDP screenshot behavior."""

from __future__ import annotations

import asyncio
import base64
from pathlib import Path

from cmodel.api.server import ApiServer
from cmodel.browser.cdp import CdpBackend, Session


def test_api_rejects_invalid_json_and_placeholder_is_explicit(tmp_path: Path) -> None:
    server = ApiServer(tmp_path / "token")
    headers = {"authorization": f"Bearer {server.token}"}
    status, _, _ = asyncio.run(server.route("POST", "/v1/ask", headers, b"not-json"))
    assert status == 400
    body = b'{"prompt":"x","stream":false}'
    status, _, _ = asyncio.run(server.route("POST", "/v1/ask", headers, body))
    assert status == 501


def test_api_rejects_oversized_body_before_reading(tmp_path: Path) -> None:
    server = ApiServer(tmp_path / "token")

    async def scenario() -> None:
        reader = asyncio.StreamReader()
        reader.feed_data(b"POST /v1/ask HTTP/1.1\r\nContent-Length: 999999\r\n\r\n")
        writes: list[bytes] = []

        class Writer:
            def write(self, data: bytes) -> None:
                writes.append(data)

            async def drain(self) -> None:
                pass

            def close(self) -> None:
                pass

        await server.handle(reader, Writer())  # type: ignore[arg-type]
        assert b"400 Bad Request" in writes[0]

    asyncio.run(scenario())


def test_api_accepts_bearer_header_over_http(tmp_path: Path) -> None:
    server = ApiServer(tmp_path / "token")

    async def scenario() -> None:
        reader = asyncio.StreamReader()
        body = b'{"prompt":"hello","stream":false}'
        reader.feed_data(
            b"POST /v1/ask HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Authorization: Bearer " + server.token.encode() + b"\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
        )
        writes: list[bytes] = []

        class Writer:
            def write(self, data: bytes) -> None:
                writes.append(data)

            async def drain(self) -> None:
                pass

            def close(self) -> None:
                pass

        await server.handle(reader, Writer())  # type: ignore[arg-type]
        assert b"HTTP/1.1 501" in writes[0]

    asyncio.run(scenario())


def test_screenshot_writes_png_bytes(tmp_path: Path) -> None:
    backend = CdpBackend.__new__(CdpBackend)
    session = Session("1", process=None)  # type: ignore[arg-type]
    session.target_id = "target"
    backend.sessions = {"1": session}
    png = b"\x89PNG\r\n\x1a\nfixture"

    async def command(
        session: Session, method: str, params: dict[str, object]
    ) -> dict[str, object]:
        assert method == "Page.captureScreenshot"
        return {"data": base64.b64encode(png).decode()}

    backend._command = command  # type: ignore[method-assign]
    target = tmp_path / "image.png"
    assert backend.call("screenshot", ["1", str(target)]) == str(target)
    assert target.read_bytes() == png
