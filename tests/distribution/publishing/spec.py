"""PyPI publication helpers and dry-run behavior."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import publish_pypi
from tests.support import ROOT


def test_expected_artifacts_match_project_version(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "cmodel-kit"\nversion = "1.2.3"\n', encoding="utf-8"
    )
    assert publish_pypi.expected_artifacts(tmp_path) == [
        "cmodel_kit-1.2.3-py3-none-any.whl",
        "cmodel_kit-1.2.3.tar.gz",
    ]


def test_validate_artifacts_requires_exact_pair(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "cmodel-kit"\nversion = "1.2.3"\n', encoding="utf-8"
    )
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "cmodel_kit-1.2.3-py3-none-any.whl").touch()
    with pytest.raises(ValueError):
        publish_pypi.validate_artifacts(tmp_path)
    (dist / "cmodel_kit-1.2.3.tar.gz").touch()
    assert len(publish_pypi.validate_artifacts(tmp_path)) == 2


def test_publish_environment_uses_uv_token() -> None:
    env = publish_pypi.publish_environment("secret-token", {"PATH": "/usr/bin"})
    assert env["UV_PUBLISH_TOKEN"] == "secret-token"
    assert env["PATH"] == "/usr/bin"


def test_publish_workflow_supports_manual_release_tag() -> None:
    workflow = (ROOT / ".github" / "workflows" / "publish-pypi.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow
    assert "inputs.tag || github.event.release.tag_name" in workflow


def test_main_fails_without_token(tmp_path: Path) -> None:
    assert publish_pypi.main({}, tmp_path) == 1


def test_main_runs_build_then_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "cmodel-kit"\nversion = "1.2.3"\n', encoding="utf-8"
    )
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "cmodel_kit-1.2.3-py3-none-any.whl").touch()
    (dist / "cmodel_kit-1.2.3.tar.gz").touch()
    calls: list[tuple[str, ...]] = []
    environments: list[str] = []

    def fake_run(
        command: tuple[str, ...],
        *,
        root: Path,
        env: dict[str, str] | None = None,
    ) -> None:
        calls.append(command)
        if env:
            environments.append(env.get("UV_PUBLISH_TOKEN", ""))

    monkeypatch.setattr(publish_pypi, "run", fake_run)
    assert publish_pypi.main({"PYPI_TOKEN": " token "}, tmp_path) == 0
    assert calls[0] == ("uv", "build", "--clear")
    assert calls[1][0] == "uv"
    assert calls[1][1] == "publish"
    assert environments[-1] == "token"
