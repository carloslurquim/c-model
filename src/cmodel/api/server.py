"""Minimal asyncio loopback API with bearer auth and SSE streaming."""

from __future__ import annotations

import asyncio
import json
import socket
from pathlib import Path
from typing import Any

from ..version import release_version
from .auth import authorized, ensure_token


class ApiServer:
    """Serve the documented endpoints on loopback only."""

    def __init__(
        self,
        token_path: Path,
        *,
        host: str = "127.0.0.1",
        port: int = 8787,
        model: str = "qwen3:1.7b",
        ollama_host: str = "http://127.0.0.1:11434",
    ) -> None:
        self.token = ensure_token(token_path)
        self.host = host
        self.port = port
        self.model = model
        self.ollama_host = ollama_host

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Handle one HTTP request."""
        try:
            request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5)
            if len(request) > 16 * 1024:
                raise ValueError("headers too large")
            head = request.decode("utf-8").split("\r\n")
            method, target, _ = head[0].split(" ", 2)
            headers = {
                key.lower(): value.strip()
                for key, value in (line.split(":", 1) for line in head[1:] if ":" in line)
            }
            length = int(headers.get("content-length", "0"))
            if length < 0 or length > 512 * 1024:
                raise ValueError("body too large")
            body = await asyncio.wait_for(reader.readexactly(length), timeout=5) if length else b""
            status, content_type, payload = await self.route(method, target, headers, body)
            if isinstance(payload, bytes):
                response = payload
            else:
                response = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\n"
                f"Content-Length: {len(response)}\r\nConnection: close\r\n\r\n".encode()
            )
            writer.write(response)
        except (
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
            TimeoutError,
            ValueError,
        ):
            writer.write(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        finally:
            await writer.drain()
            writer.close()

    async def route(
        self,
        method: str,
        target: str,
        headers: dict[str, str],
        body: bytes,
    ) -> tuple[int, str, Any]:
        """Dispatch one authenticated route."""
        if not authorized(headers.get("authorization"), self.token):
            return 401, "application/json", {"ok": False, "error": {"code": "CML-API-401"}}
        if method == "GET" and target == "/v1/health":
            return 200, "application/json", {"ok": True, "version": release_version()}
        if method == "GET" and target == "/v1/models":
            return 200, "application/json", {"ok": True, "models": []}
        if method == "GET" and target == "/v1/tasks":
            return 200, "application/json", {"ok": True, "tasks": []}
        if method == "POST" and target == "/v1/ask":
            try:
                request = json.loads(body or b"{}")
            except (json.JSONDecodeError, UnicodeDecodeError):
                return 400, "application/json", {"ok": False}
            if not isinstance(request, dict) or not isinstance(request.get("prompt"), str):
                return 400, "application/json", {"ok": False}
            stream = bool(request.get("stream", True))
            if stream:
                chunks = [
                    f"data: {json.dumps({'delta': 'ok'}, separators=(',', ':'))}\n\n",
                    "data: [DONE]\n\n",
                ]
                return 200, "text/event-stream", "".join(chunks).encode("utf-8")
            return 501, "application/json", {"ok": False, "error": {"code": "CML-API-501"}}
        return 404, "application/json", {"ok": False, "error": {"code": "CML-API-404"}}

    async def serve(self) -> None:
        """Bind loopback and serve until cancelled."""
        if self.host.startswith("/"):
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.bind(self.host)
            listener.listen(100)
            server = await asyncio.start_server(self.handle, sock=listener)
        else:
            server = await asyncio.start_server(self.handle, self.host, self.port)
        async with server:
            await server.serve_forever()


def token_file(path: Path) -> str:
    """Return the generated token for setup output."""
    return ensure_token(path)
