"""Loopback API command."""

from __future__ import annotations

import argparse
import asyncio

from ...api.server import ApiServer
from ...app import RuntimeContext
from ...errors import CmlError
from .. import style


def run(args: argparse.Namespace, context: RuntimeContext) -> int:
    """Run the API server with a generated 0600 token."""
    if not context.config.experiments.api:
        raise CmlError(
            "CML-E010",
            "api is experimental; set [experiments] api = true",
            exit_code=3,
        )
    if not context.config.api.enabled:
        raise CmlError("CML-CFG-002", "api is disabled; set [api] enabled=true")
    host = args.socket or context.config.api.host
    if host not in {"127.0.0.1", "::1"} and not host.startswith("/"):
        raise CmlError("CML-CFG-003", "api host must be loopback or a socket path")
    port = args.port or context.config.api.port
    server = ApiServer(
        context.paths.api_token,
        host=host,
        port=port,
        model=context.config.core.model,
        ollama_host=context.config.ollama.host,
    )
    style.console().print(style.info(f"api token: {server.token}"))
    try:
        asyncio.run(server.serve())
    except KeyboardInterrupt:
        return 130
    return 0
