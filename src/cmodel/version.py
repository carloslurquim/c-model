"""Version metadata, source revision, and optional GitHub release check."""

from __future__ import annotations

import os
import sys

_GITHUB_RELEASE_URL = "https://api.github.com/repos/carloslurquim/c-model/releases/latest"
_GITHUB_CACHE: dict[str, str | None] = {}


def _module_dir() -> str:
    return os.path.dirname(os.path.abspath(__file__))


def _pyproject_roots() -> tuple[str, ...]:
    """Return candidate directories for a source or packaged pyproject."""
    module_dir = _module_dir()
    roots = [module_dir, os.path.dirname(module_dir), os.path.dirname(os.path.dirname(module_dir))]
    frozen = getattr(sys, "_MEIPASS", None)
    if isinstance(frozen, str):
        roots.append(frozen)
    return tuple(roots)


def _source_version() -> str | None:
    """Read the project version without importing metadata modules."""
    for root in _pyproject_roots():
        try:
            with open(os.path.join(root, "pyproject.toml"), encoding="utf-8") as handle:
                lines = handle.readlines()
        except OSError:
            continue
        in_project = False
        for line in lines:
            stripped = line.strip()
            if stripped == "[project]":
                in_project = True
                continue
            if stripped.startswith("["):
                in_project = False
            if in_project and stripped.startswith("version"):
                parts = stripped.split("=", 1)
                if len(parts) == 2:
                    return parts[1].strip().strip("\"'")
    return None


def release_version() -> str:
    """Return the package version from installed metadata or pyproject.toml."""
    from importlib.metadata import PackageNotFoundError
    from importlib.metadata import version as metadata_version

    try:
        return metadata_version("cmodel-kit")
    except PackageNotFoundError:
        return _source_version() or "0.0.0"


def fast_release_version() -> str:
    """Return the version from pyproject for source checkouts, metadata otherwise."""
    return _source_version() or release_version()


def _git_dir() -> str | None:
    """Return the source checkout Git directory when present."""
    root = os.path.dirname(os.path.dirname(_module_dir()))
    git_dir = os.path.join(root, ".git")
    return git_dir if os.path.exists(git_dir) else None


def _read_head(git_dir: str) -> str | None:
    """Read HEAD from loose refs or packed-refs without spawning Git."""
    try:
        with open(os.path.join(git_dir, "HEAD"), encoding="utf-8") as handle:
            head = handle.read().strip()
    except OSError:
        return None
    if not head.startswith("ref: "):
        return head or None
    ref = head[5:].strip()
    try:
        with open(os.path.join(git_dir, ref), encoding="utf-8") as handle:
            return handle.read().strip() or None
    except OSError:
        pass
    try:
        with open(os.path.join(git_dir, "packed-refs"), encoding="utf-8") as handle:
            for line in handle:
                if line.endswith(" " + ref + "\n"):
                    return line.split(" ", 1)[0].strip() or None
    except OSError:
        pass
    return None


def _git_sha() -> str | None:
    """Return the short source revision, or None when Git is unavailable."""
    git_dir = _git_dir()
    if not git_dir:
        return None
    head = _read_head(git_dir)
    return head[:8] if head else None


def runtime_version() -> str:
    """Return the release version plus a local revision for source checkouts."""
    version = release_version()
    if "+" in version:
        return version
    sha = _git_sha()
    return f"{version}+g{sha}" if sha else version


def fast_runtime_version() -> str:
    """Return a lightweight source-aware version for the CLI fast path."""
    version = fast_release_version()
    if "+" in version:
        return version
    sha = _git_sha()
    return f"{version}+g{sha}" if sha else version


def github_version() -> str | None:
    """Return the latest GitHub release version, or None when unavailable."""
    import json
    from urllib.request import Request, urlopen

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
