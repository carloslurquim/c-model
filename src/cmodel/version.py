"""Version metadata, source revision, and optional GitHub release check."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as metadata_version
from pathlib import Path
from urllib.request import Request, urlopen

_GITHUB_RELEASE_URL = "https://api.github.com/repos/carloslurquim/c-model/releases/latest"
_GITHUB_CACHE: dict[str, str | None] = {}


def _pyproject_path() -> Path | None:
    """Return the packaged or source pyproject path without using the CWD."""
    candidates = [Path(__file__).resolve().parent / "pyproject.toml"]
    if len(Path(__file__).resolve().parents) > 2:
        candidates.append(Path(__file__).resolve().parents[2] / "pyproject.toml")
    frozen = getattr(sys, "_MEIPASS", None)
    if isinstance(frozen, str):
        candidates.append(Path(frozen) / "pyproject.toml")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def release_version() -> str:
    """Return the package version from installed metadata or pyproject.toml."""
    try:
        return metadata_version("cmodel")
    except PackageNotFoundError:
        path = _pyproject_path()
        if path is None:
            return "0.0.0"
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return str(data["project"]["version"])


def _git_sha() -> str | None:
    """Return the short source revision, or None when Git is unavailable."""
    parents = Path(__file__).resolve().parents
    if len(parents) < 3:
        return None
    root = parents[2]
    if not (root / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short=8", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
            timeout=1,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def runtime_version() -> str:
    """Return the release version plus a local revision for source checkouts."""
    version = release_version()
    if "+" in version:
        return version
    sha = _git_sha()
    return f"{version}+g{sha}" if sha else version


def github_version() -> str | None:
    """Return the latest GitHub release version, or None when unavailable."""
    key = release_version()
    if key in _GITHUB_CACHE:
        return _GITHUB_CACHE[key]
    request = Request(
        _GITHUB_RELEASE_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "cml"},
    )
    result: str | None = None
    try:
        with urlopen(request, timeout=2) as response:
            payload = json.load(response)
        tag = payload.get("tag_name") if isinstance(payload, dict) else None
        if isinstance(tag, str) and tag:
            result = tag.removeprefix("v")
    except (OSError, ValueError, TimeoutError):
        result = None
    _GITHUB_CACHE[key] = result
    return result
