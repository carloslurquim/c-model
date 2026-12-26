"""Minimal Chrome DevTools Protocol client over websockets."""

from __future__ import annotations

import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.request import urlopen

from ..errors import CmError
from .backend import BrowserStatus, detect_browser


@dataclass(slots=True)
class Session:
    """One browser tab session."""

    id: str
    process: subprocess.Popen[bytes]
    target_id: str = ""
    port: int = 0
    messages: dict[int, asyncio.Future[Any]] = field(default_factory=dict)
    counter: int = 0
    profile: Path | None = None


class CdpBackend:
    """Launch a detected browser and drive it over CDP."""

    def __init__(self, status: BrowserStatus | None = None) -> None:
        self.status = status or detect_browser()
        self.sessions: dict[str, Session] = {}

    def call(self, name: str, args: list[Any]) -> Any:
        """Run one browser operation through a synchronous wrapper."""
        return asyncio.run(self._call(name, args))

    async def _call(self, name: str, args: list[Any]) -> Any:
        """Run one browser operation asynchronously."""
        if name == "open":
            return self.open(str(args[0]))
        session = self.sessions.get(str(args[0]))
        if session is None:
            raise CmError("CM-E504", f"unknown browser session: {args[0]}")
        if name == "close":
            removed = self.sessions.pop(session.id)
            process = removed.process
            process.terminate()
            process.wait(timeout=5)
            if removed.profile is not None:
                shutil.rmtree(removed.profile, ignore_errors=True)
            return True
        if name == "goto":
            await self._command(session, "Page.navigate", {"url": str(args[1])})
            await asyncio.sleep(0.2)
            return True
        if name == "screenshot":
            result = await self._command(session, "Page.captureScreenshot", {"format": "png"})
            Path(str(args[1])).write_bytes(base64.b64decode(result["data"], validate=True))
            return str(args[1])
        if name in {"title", "text", "click", "fill", "eval_js"}:
            expression = {
                "title": "document.title",
                "text": "document.body.innerText.slice(0,131072)",
                "click": f"document.querySelector({json.dumps(str(args[1]))}).click()",
                "fill": (
                    f"document.querySelector({json.dumps(str(args[1]))}).value = "
                    f"{json.dumps(str(args[2]))}"
                ),
                "eval_js": str(args[1]),
            }[name]
            result = await self._command(
                session, "Runtime.evaluate", {"expression": expression, "returnByValue": True}
            )
            value = result.get("result", {}).get("result", {}).get("value")
            return value
        raise CmError("CM-E504", f"unknown browser operation: {name}")

    def open(self, url: str) -> str:
        """Launch a browser with a fresh loopback debugging port."""
        if not self.status.available or self.status.executable is None:
            raise CmError("CM-E504", "no Chromium or Chrome binary found")
        for port in range(9222, 9252):
            if not _port_open(port):
                break
        else:
            raise CmError("CM-E504", "no free CDP port")
        profile = Path(tempfile.mkdtemp(prefix="cml-browser-"))
        process = subprocess.Popen(
            [
                self.status.executable,
                "--headless=new",
                f"--remote-debugging-port={port}",
                "--no-first-run",
                "--no-default-browser-check",
                f"--user-data-dir={profile}",
                url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                with urlopen(f"http://127.0.0.1:{port}/json/list", timeout=0.2) as response:
                    targets = json.loads(response.read())
                if isinstance(targets, list) and targets:
                    session = Session(str(port), process, str(targets[0].get("id", "")))
                    self.sessions[session.id] = session
                    session.profile = profile
                    return session.id
            except OSError:
                time.sleep(0.05)
        process.terminate()
        process.wait(timeout=5)
        shutil.rmtree(profile, ignore_errors=True)
        raise CmError("CM-E504", "browser did not expose CDP")

    async def _command(
        self, session: Session, method: str, params: dict[str, Any]
    ) -> dict[str, Any]:
        """Send one CDP command over websockets."""
        import websockets

        uri = f"ws://127.0.0.1:{session.port}/devtools/page/{session.target_id}"
        async with websockets.connect(uri) as connection:
            session.counter += 1
            identifier = session.counter
            await connection.send(
                json.dumps({"id": identifier, "method": method, "params": params})
            )
            while True:
                incoming = json.loads(await connection.recv())
                if incoming.get("id") == identifier:
                    return dict(incoming)


def _port_open(port: int) -> bool:
    """Return True when a loopback port is already listening."""
    import socket

    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def create_backend() -> CdpBackend | None:
    """Return a CDP backend when a browser binary exists."""
    status = detect_browser()
    return CdpBackend(status) if status.available else None
