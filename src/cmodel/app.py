"""RuntimeContext composition for C-Model."""

from __future__ import annotations

import os
from argparse import Namespace
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .config import Config, load_config, resolve_config_paths
from .paths import Paths


@dataclass(frozen=True, slots=True)
class RuntimeContext:
    """Explicit runtime state shared by commands."""

    config: Config
    paths: Paths


def build_context(
    args: Namespace, env: Mapping[str, str] | None = None, *, create_config: bool = True
) -> RuntimeContext:
    """Build the context from CLI flags, configuration, and environment."""
    environment = os.environ if env is None else env
    config_arg = getattr(args, "config", None)
    config_path = Path(config_arg) if config_arg else None
    config = load_config(config_path, environment, create=create_config)
    return RuntimeContext(config, resolve_config_paths(config, environment))
