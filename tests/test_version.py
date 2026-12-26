"""Version resolution, source revision, and optional GitHub lookup."""

from __future__ import annotations

import urllib.request

import pytest

from cmodel import version as version_module
from cmodel.version import release_version, runtime_version


def test_runtime_version_without_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(version_module, "_git_sha", lambda: None)
    assert runtime_version() == release_version()


def test_runtime_version_appends_source_sha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(version_module, "_git_sha", lambda: "abc12345")
    assert runtime_version() == f"{release_version()}+gabc12345"


def test_github_check_degrades_without_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(*args: object, **kwargs: object) -> object:
        raise OSError("offline")

    monkeypatch.setattr(version_module, "_GITHUB_CACHE", {})
    monkeypatch.setattr(urllib.request, "urlopen", offline)
    assert version_module.github_version() is None


def test_github_check_is_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    class Response:
        def __enter__(self) -> Response:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"tag_name":"v9.8.7"}'

    def fake_urlopen(*args: object, **kwargs: object) -> Response:
        calls.append(1)
        return Response()

    monkeypatch.setattr(version_module, "_GITHUB_CACHE", {})
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    assert version_module.github_version() == "9.8.7"
    assert version_module.github_version() == "9.8.7"
    assert len(calls) == 1


def test_default_version_display_has_no_network(
    monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    from argparse import Namespace

    from cmodel.cli.commands import version as version_command

    def offline(*args: object, **kwargs: object) -> object:
        raise AssertionError("network used by default version display")

    monkeypatch.setattr(urllib.request, "urlopen", offline)
    assert version_command.run(Namespace(check_github=False)) == 0
    output = str(capsys.readouterr().out)
    assert f"cml {runtime_version()}" in output
    assert "github:" not in output


def test_no_git_directory_does_not_break_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(version_module, "_git_dir", lambda: None)
    assert runtime_version() == release_version()


def test_fast_version_matches_runtime_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(version_module, "_git_sha", lambda: "abc12345")
    assert version_module.fast_runtime_version() == runtime_version()
