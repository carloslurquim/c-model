"""Build, validate, and publish cmodel-kit to PyPI."""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DISTRIBUTION = "cmodel_kit"


def project_version(root: Path = ROOT) -> str:
    """Read the version from pyproject.toml."""
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def expected_artifacts(root: Path = ROOT) -> list[str]:
    """Return the exact distribution file names for this version."""
    version = project_version(root)
    return [
        f"{DISTRIBUTION}-{version}-py3-none-any.whl",
        f"{DISTRIBUTION}-{version}.tar.gz",
    ]


def artifacts(root: Path = ROOT) -> list[Path]:
    """Return the built distributions in a stable order."""
    dist = root / "dist"
    return sorted((*dist.glob(f"{DISTRIBUTION}-*.whl"), *dist.glob(f"{DISTRIBUTION}-*.tar.gz")))


def validate_artifacts(root: Path = ROOT) -> list[Path]:
    """Fail unless the build produced exactly one wheel and one sdist."""
    files = artifacts(root)
    names = [path.name for path in files]
    expected = sorted(expected_artifacts(root))
    if names != expected:
        print(f"Expected {expected}, found {names}.", file=sys.stderr)
        raise ValueError("unexpected distribution artifacts")
    return files


def publish_environment(token: str, env: Mapping[str, str]) -> dict[str, str]:
    """Return the environment uv uses for token authentication."""
    return {**env, "UV_PUBLISH_TOKEN": token}


def run(command: Sequence[str], *, root: Path = ROOT, env: Mapping[str, str] | None = None) -> None:
    """Run one command from the repository root."""
    subprocess.run(command, cwd=root, check=True, env=env)


def main(env: Mapping[str, str] | None = None, root: Path = ROOT) -> int:
    """Build, validate, and upload the two source distributions."""
    environment = os.environ if env is None else env
    token = environment.get("PYPI_TOKEN", "").strip()
    if not token:
        print("Set PYPI_TOKEN to a PyPI API token.", file=sys.stderr)
        return 1
    try:
        run(("uv", "build", "--clear"), root=root, env=environment)
        files = validate_artifacts(root)
        names = [str(path.relative_to(root)) for path in files]
        run(("uv", "publish", *names), root=root, env=publish_environment(token, environment))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"PyPI publication failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
