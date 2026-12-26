"""Bounded urllib HTTP helpers with redirect authorization."""

import json
import urllib.request
from http.client import HTTPMessage
from typing import IO

from .capabilities import require_cap
from .errors import CmError


def _request(
    url: str, *, headers: dict[str, str] | None, timeout_s: float | None, data: bytes | None = None
) -> bytes:
    require_cap("net", url)

    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(
            self,
            req: urllib.request.Request,
            fp: IO[bytes],
            code: int,
            msg: str,
            headers: HTTPMessage,
            newurl: str,
        ) -> urllib.request.Request | None:
            require_cap("net", newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(Redirect)
    request = urllib.request.Request(url, data=data, headers=headers or {})
    with opener.open(request, timeout=timeout_s or 30) as response:
        body = response.read(512 * 1024 + 1)
    if len(body) > 512 * 1024:
        raise CmError("CM-E603", "HTTP response exceeds 512 KiB")
    return bytes(body)


def get(url: str, *, headers: dict[str, str] | None = None, timeout_s: float | None = None) -> str:
    return _request(url, headers=headers, timeout_s=timeout_s).decode("utf-8")


def authorized_opener() -> urllib.request.OpenerDirector:
    """Return an opener that authorizes every redirect target."""

    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(
            self,
            req: urllib.request.Request,
            fp: IO[bytes],
            code: int,
            msg: str,
            headers: HTTPMessage,
            newurl: str,
        ) -> urllib.request.Request | None:
            require_cap("net", newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return urllib.request.build_opener(Redirect)


def post_json(
    url: str,
    payload: dict[str, object],
    *,
    headers: dict[str, str] | None = None,
    timeout_s: float | None = None,
) -> dict[str, object]:
    request_headers = {"Content-Type": "application/json", **(headers or {})}
    value = json.loads(
        _request(
            url, headers=request_headers, timeout_s=timeout_s, data=json.dumps(payload).encode()
        )
    )
    if not isinstance(value, dict):
        raise CmError("CM-E502", "JSON response is not an object")
    return value
