"""XDG path resolution for C-Model."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Paths:
    """Resolved filesystem locations used by the runtime."""

    config_dir: Path
    config_file: Path
    data_dir: Path
    scripts_dir: Path
    plugins_dir: Path
    state_dir: Path
    state_db: Path
    log_file: Path
    cache_dir: Path
    api_token: Path


def _expand(value: str, home: Path) -> Path:
    """Expand tilde paths without reading process-global environment state."""
    if value == "~":
        return home
    if value.startswith("~/"):
        return home.joinpath(value[2:])
    return Path(value)


def resolve_paths(env: Mapping[str, str], overrides: Mapping[str, str] | None = None) -> Paths:
    """Resolve XDG paths, applying configured path overrides."""
    home = Path(env.get("HOME") or Path.home())
    config_home = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "cml"
    data_home = Path(env.get("XDG_DATA_HOME") or home / ".local/share") / "cml"
    cache_home = Path(env.get("XDG_CACHE_HOME") or home / ".cache") / "cml"
    values = {
        "scripts": str(data_home / "scripts"),
        "plugins": str(data_home / "plugins"),
        "state": str(data_home / "state.db"),
        "log": str(data_home / "cmodel.log"),
    }
    if overrides:
        values.update(overrides)
    state_db = _expand(values["state"], home)
    return Paths(
        config_dir=config_home,
        config_file=config_home / "cml.toml",
        data_dir=data_home,
        scripts_dir=_expand(values["scripts"], home),
        plugins_dir=_expand(values["plugins"], home),
        state_dir=state_db.parent,
        state_db=state_db,
        log_file=_expand(values["log"], home),
        cache_dir=cache_home,
        api_token=config_home / "api.token",
    )


def ensure_dirs(paths: Paths) -> None:
    """Create runtime directories before files are opened."""
    for path in (
        paths.config_dir,
        paths.data_dir,
        paths.scripts_dir,
        paths.plugins_dir,
        paths.state_dir,
        paths.cache_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)
        os.chmod(path, 0o700)
