#!/usr/bin/env python3
"""Check that tag, metadata, pyproject, and changelog agree on one version."""

from __future__ import annotations

import os
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from cmodel.version import release_version  # noqa: E402


def main() -> int:
    """Validate release inputs and print the agreed version."""
    tag = os.environ.get("TAG", "").removeprefix("v") or release_version()
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    package = release_version()
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = [
        match.group(1)
        for line in changelog.splitlines()
        if (match := re.match(r"## \[([^\]]+)\]", line)) is not None
    ]
    if headings and headings[0] == "Unreleased":
        headings = headings[1:]
    top = headings[0] if headings else ""
    versions = {tag, str(pyproject["project"]["version"]), package, top}
    if len(versions) != 1 or not tag:
        print(f"version mismatch: tag={tag} pyproject={pyproject['project']['version']} "
              f"package={package} changelog={top}", file=sys.stderr)
        return 1
    print(f"release consistency: {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
