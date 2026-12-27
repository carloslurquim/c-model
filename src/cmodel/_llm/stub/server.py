"""Minimal stdlib asyncio HTTP server that emulates Ollama endpoints."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast


@dataclass
class StubConfig:
    """Configurable behavior for the Ollama stub."""

    models: tuple[str, ...] = ("qwen3:1.7b",)
    capabilities: tuple[str, ...] = ("thinking", "completion")
    chat_chunks: tuple[str, ...] = ("Hel", "lo")
    chat_delay_ms: int = 0
    pull_total: int | None = 100
    pull_steps: int = 4
    bad_json: bool = False
    valid_json: str = '{"ok": true}'
    valid_json_after: int = 1


class StubOllamaServer:
    """Serve Ollama-compatible JSON and NDJSON responses on loopback."""

    def __init__(self, config: StubConfig | None = None) -> None:
        self.config = config or StubConfig()
        self.request_paths: list[str] = []
        self.request_times: list[float] = []
        self.request_times_wall: list[float] = []
        self.request_wall_by_path: list[tuple[str, float]] = []
        self.chat_calls = 0
        self.pull_calls = 0
        self.disconnects = 0
        self._server: asyncio.AbstractServer | None = None
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ready = threading.Event()

    @property
    def host(self) -> str:
        """Return the base URL for the running stub."""
        if self._server is None:
            raise RuntimeError("stub server is not running")
        sockets = cast(asyncio.Server, self._server).sockets
        if not sockets:
            raise RuntimeError("stub server has no sockets")
        port = sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}"

    async def start(self) -> None:
        """Start serving on an ephemeral loopback port."""
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)

    async def stop(self) -> None:
        """Stop serving and wait for the socket to close."""
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()

    def start_thread(self) -> None:
        """Start the stub in a background thread for subprocess tests."""
        self._ready.clear()
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()
        if not self._ready.wait(5):
            raise RuntimeError("stub server did not start")

    def stop_thread(self) -> None:
        """Stop the background stub thread."""
        if self._loop is None or self._thread is None:
            return
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=5)

    def _thread_main(self) -> None:
        """Own an event loop for the background thread."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.create_task(self.start())
        self._loop.call_later(0.01, self._ready.set)
        self._loop.run_forever()
        pending = asyncio.all_tasks(self._loop)
        for task in pending:
            task.cancel()
        self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        if self._server is not None:
            self._loop.run_until_complete(self.stop())
        self._loop.close()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Handle one HTTP request."""
        try:
            head = await reader.readuntil(b"\r\n\r\n")
            lines = head.decode("utf-8").split("\r\n")
            method, path, _ = lines[0].split(" ", 2)
            length = 0
            for line in lines[1:]:
                if line.lower().startswith("content-length:"):
                    length = int(line.split(":", 1)[1].strip())
            body = b""
            if length:
                body = await reader.readexactly(length)
            self.request_paths.append(path)
            self.request_times.append(time.perf_counter())
            wall = time.time()
            self.request_times_wall.append(wall)
            self.request_wall_by_path.append((path, wall))
            await self._dispatch(method, path, body, reader, writer)
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            self.disconnects += 1
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                self.disconnects += 1

    async def _dispatch(
        self,
        method: str,
        path: str,
        body: bytes,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Route a request to a canonical Ollama endpoint."""
        if path == "/api/version":
            self._json(writer, {"version": "0.0.0-stub"})
            return
        if path == "/api/tags":
            self._json(writer, {"models": self._model_list()})
            return
        if path == "/api/ps":
            self._json(writer, {"models": self._model_list()})
            return
        if path == "/api/show":
            self._json(
                writer,
                {
                    "modified_at": "2026-01-01T00:00:00Z",
                    "template": "",
                    "modelfile": "",
                    "license": "",
                    "licenses": [],
                    "details": {},
                    "model_info": {},
                    "parameters": "",
                    "capabilities": list(self.config.capabilities),
                },
            )
            return
        if path in {"/api/delete", "/api/copy"}:
            self._json(writer, {"status": "ok"})
            return
        if path in {"/api/chat", "/api/generate"}:
            await self._stream_chat(path, body, reader, writer)
            return
        if path == "/api/pull":
            await self._stream_pull(reader, writer)
            return
        self._json(writer, {"error": f"unknown path {path}"}, status=404)

    def _model_list(self) -> list[dict[str, Any]]:
        """Return the configured model list payload."""
        return [
            {
                "name": name,
                "model": name,
                "modified_at": "2026-01-01T00:00:00Z",
                "size": 1024,
                "digest": "sha256:stub",
            }
            for name in self.config.models
        ]

    def _json(
        self, writer: asyncio.StreamWriter, payload: dict[str, Any], *, status: int = 200
    ) -> None:
        """Write one JSON response."""
        encoded = json.dumps(payload).encode("utf-8")
        header = (
            f"HTTP/1.1 {status} {'OK' if status == 200 else 'Not Found'}\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(encoded)}\r\n"
            "Connection: close\r\n\r\n"
        )
        writer.write(header.encode("ascii") + encoded)

    async def _start_ndjson(self, writer: asyncio.StreamWriter) -> None:
        """Write NDJSON chunked response headers."""
        writer.write(
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: application/x-ndjson\r\n"
            b"Transfer-Encoding: chunked\r\n"
            b"Connection: close\r\n\r\n"
        )
        await writer.drain()

    async def _write_chunk(self, writer: asyncio.StreamWriter, payload: dict[str, Any]) -> None:
        """Write one NDJSON chunk."""
        encoded = json.dumps(payload).encode("utf-8") + b"\n"
        writer.write(f"{len(encoded):x}\r\n".encode("ascii") + encoded + b"\r\n")
        await writer.drain()

    async def _delay_or_disconnect(self, reader: asyncio.StreamReader, delay_ms: int) -> bool:
        """Wait while watching for the client closing the connection."""
        deadline = asyncio.get_running_loop().time() + delay_ms / 1000
        while True:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                return True
            try:
                data = await asyncio.wait_for(reader.read(1), min(0.01, remaining))
            except TimeoutError:
                continue
            if data == b"":
                self.disconnects += 1
                return False

    async def _end_ndjson(self, writer: asyncio.StreamWriter) -> None:
        """Terminate a chunked response."""
        writer.write(b"0\r\n\r\n")
        await writer.drain()

    async def _stream_chat(
        self, path: str, body: bytes, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Stream chat or generate chunks with optional delay and bad JSON."""
        self.chat_calls += 1
        await self._start_ndjson(writer)
        chunks: tuple[str, ...]
        if self.config.bad_json and self.chat_calls <= self.config.valid_json_after:
            chunks = ("not-json",)
        elif self.config.bad_json:
            chunks = (self.config.valid_json,)
        else:
            chunks = self.config.chat_chunks
        field_name = "message" if path == "/api/chat" else "response"
        for chunk in chunks:
            if not await self._delay_or_disconnect(reader, self.config.chat_delay_ms):
                return
            if field_name == "message":
                content: Any = {"role": "assistant", "content": chunk}
            else:
                content = chunk
            await self._write_chunk(writer, {field_name: content, "done": False})
        await self._write_chunk(
            writer,
            {
                "model": self.config.models[0],
                "done": True,
                "done_reason": "stop",
                "eval_count": max(1, len(chunks)),
                "eval_duration": 100_000_000,
                "load_duration": 10_000_000,
                "total_duration": 120_000_000,
                "prompt_eval_count": 1,
                **(
                    {"message": {"role": "assistant", "content": ""}}
                    if field_name == "message"
                    else {"response": ""}
                ),
            },
        )
        await self._end_ndjson(writer)

    async def _stream_pull(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """Stream determinate or indeterminate pull progress."""
        self.pull_calls += 1
        await self._start_ndjson(writer)
        total = self.config.pull_total
        steps = max(1, self.config.pull_steps)
        for step in range(1, steps + 1):
            if not await self._delay_or_disconnect(reader, 20):
                return
            payload: dict[str, Any] = {"status": "pulling", "digest": "sha256:stub"}
            if total is None:
                payload["completed"] = step * 1024
            else:
                payload["completed"] = total * step // steps
                payload["total"] = total
            await self._write_chunk(writer, payload)
        final: dict[str, Any] = {"status": "success", "digest": "sha256:stub"}
        if total is None:
            final["completed"] = steps * 1024
        else:
            final["completed"] = total
            final["total"] = total
        await self._write_chunk(writer, final)
        await self._end_ndjson(writer)


def serve_forever(config: StubConfig | None = None) -> Callable[[], Awaitable[None]]:
    """Return a coroutine function that runs the stub until cancelled."""
    server = StubOllamaServer(config)

    async def run() -> None:
        await server.start()
        await asyncio.Event().wait()

    return run
