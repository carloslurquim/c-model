"""Built artifact layout, typing metadata, and bundle exclusions."""

from __future__ import annotations

import zipfile
from pathlib import Path

from cmodel import __version__

ROOT = Path(__file__).resolve().parent.parent


def test_bundle_zip_extracts_to_cml_directory() -> None:
    archive_path = ROOT / "dist" / f"cml-linux-x86_64-{__version__}.zip"
    assert archive_path.exists(), "run scripts/build.sh before bundle tests"
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
    assert names
    assert all(name == "cml" or name.startswith("cml/") for name in names)
    assert any(name.startswith("cml/cml") for name in names)


def test_bundle_wheel_includes_typing_marker() -> None:
    wheels = list((ROOT / "dist").glob("cmodel-*.whl"))
    assert wheels, "run uv build before bundle tests"
    with zipfile.ZipFile(wheels[0]) as wheel:
        assert "cmodel/py.typed" in wheel.namelist()


def test_bundle_excludes_stub_and_development_modules() -> None:
    root = ROOT / "dist" / "cml"
    assert root.exists(), "run scripts/build.sh before bundle tests"
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(root).parts
        assert not any(part in {"mypy", "pytest", "ruff"} for part in parts)
        assert not ("_llm" in parts and "stub" in parts)
