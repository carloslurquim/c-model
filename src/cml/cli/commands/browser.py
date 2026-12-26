"""Browser detection and CDP commands."""

from __future__ import annotations

import argparse
import json

from ...app import RuntimeContext
from ...browser.backend import detect_browser
from ...browser.cdp import CdpBackend
from ...errors import CmError


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run one browser command."""
    if not context.config.experiments.browser:
        raise CmError("CM-E702", "browser tools are experimental; set [experiments] browser = true")
    action = getattr(args, "action", None) or "status"
    status = detect_browser()
    data: dict[str, object] = {"executable": status.executable, "available": status.available}
    if action == "status":
        print(f"browser: {status.executable or 'not found'}")
    elif action == "install":
        print("install Chromium or Chrome outside cml; browsers are never bundled")
    elif action in {"open", "screenshot"}:
        if not status.available:
            raise CmError("CM-E504", "no Chromium or Chrome binary found")
        backend = CdpBackend(status)
        session = backend.open(args.url)
        if action == "screenshot":
            backend.call("screenshot", [session, args.path])
            print(args.path)
        else:
            print(session)
        backend.call("close", [session])
    else:
        raise CmError("CM-E501", f"unknown browser action: {action}")
    if getattr(args, "json", False):
        print(
            json.dumps(
                {"ok": True, "command": "browser", "data": data, "error": None, "metrics": {}}
            )
        )
    return 0
