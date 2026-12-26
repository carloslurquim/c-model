"""Network builtins with capability and response-size checks."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from ...errors import CmError
from ...sandbox.policy import authorize_net
from . import BuiltinContext

_RESPONSE_CAP = 512 * 1024


class _PolicyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Recheck the allowlist for every redirect target."""

    def __init__(self, policy: Any) -> None:
        self.policy = policy

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Any:
        """Authorize the new URL before following the redirect."""
        authorize_net(self.policy, newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(request: urllib.request.Request, policy: Any) -> Any:
    """Authorize and open one URL with redirect revalidation."""
    authorize_net(policy, request.full_url)
    opener = urllib.request.build_opener(_PolicyRedirectHandler(policy))
    return opener.open(request, timeout=15.0)


def call(name: str, args: list[Any], context: BuiltinContext) -> Any:
    """Dispatch one net builtin."""
    if name not in {"get", "post_json"}:
        raise CmError("CM-E504", f"unknown net builtin: {name}")
    url = str(args[0])
    data = None
    headers = {"User-Agent": "cml/0.1"}
    if name == "post_json":
        data = json.dumps(args[1]).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, headers=headers, method="GET" if data is None else "POST"
    )
    try:
        with _open(request, context.policy) as response:
            body = response.read(_RESPONSE_CAP + 1)
            status = int(response.status)
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise CmError("CM-E504", f"external call failed: {exc}") from exc
    text = body.decode("utf-8", errors="replace")
    truncated = len(text) > _RESPONSE_CAP
    return {"status": status, "text": text[:_RESPONSE_CAP], "truncated": truncated}
