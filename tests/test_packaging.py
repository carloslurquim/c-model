"""Built artifact layout, typing metadata, and bundle exclusions."""

from __future__ import annotations

import subprocess
import tempfile
import zipfile
from pathlib import Path

from cmodel.version import release_version

ROOT = Path(__file__).resolve().parent.parent


def test_bundle_zip_extracts_to_cml_directory() -> None:
    archive_path = ROOT / "dist" / f"cml-linux-x86_64-{release_version()}.zip"
    assert archive_path.exists(), "run scripts/build.sh before bundle tests"
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
    assert names
    assert all(name == "cml" or name.startswith("cml/") for name in names)
    assert any(name.startswith("cml/cml") for name in names)
    assert any(name.endswith("cmodel/assets/banner.txt") for name in names)


def test_extracted_bundle_reports_version() -> None:
    archive_path = ROOT / "dist" / f"cml-linux-x86_64-{release_version()}.zip"
    assert archive_path.exists(), "run scripts/build.sh before bundle tests"
    with zipfile.ZipFile(archive_path) as archive, tempfile.TemporaryDirectory() as temporary:
        archive.extractall(temporary)
        binary = Path(temporary) / "cml" / "cml"
        binary.chmod(0o755)
        result = subprocess.run(
            [str(binary), "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    assert result.returncode == 0, result.stderr
    assert f"cml {release_version()} (C-Model)" in result.stdout


def test_bundle_wheel_includes_typing_marker() -> None:
    wheels = list((ROOT / "dist").glob("cmodel_kit-*.whl"))
    assert wheels, "run uv build before bundle tests"
    with zipfile.ZipFile(wheels[0]) as wheel:
        names = wheel.namelist()
    assert "cmodel/py.typed" in names
    assert "cmodel/assets/banner.txt" in names
    assert not any("stub" in name for name in names)
    assert not any(name.split("/")[-1] in {"pytest", "mypy", "ruff"} for name in names)


def test_bundle_excludes_stub_and_development_modules() -> None:
    root = ROOT / "dist" / "cml"
    assert root.exists(), "run scripts/build.sh before bundle tests"
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        parts = path.relative_to(root).parts
        assert not any(part in {"mypy", "pytest", "ruff"} for part in parts)
        assert not ("_llm" in parts and "stub" in parts)


def test_bundle_contains_banner_asset() -> None:
    root = ROOT / "dist" / "cml"
    assert root.exists(), "run scripts/build.sh before bundle tests"
    assets = [path for path in root.rglob("banner.txt") if path.parent.name == "assets"]
    assert assets
    assert any(path.parent.parent.name == "cmodel" for path in assets)
    assert all(path.read_text(encoding="utf-8").strip() for path in assets)
