"""Canonical banner loading and graceful fallback."""

from __future__ import annotations

import os

import pytest

from cmodel.cli import banner


def test_missing_banner_is_graceful(
    tmp_path: object, monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    monkeypatch.setattr(banner, "BANNER_PATH", tmp_path / "missing.txt")
    assert banner.print_banner() is False
    assert capsys.readouterr().out == ""


def test_banner_compacts_on_narrow_terminals(
    monkeypatch: pytest.MonkeyPatch, capsys: object
) -> None:
    monkeypatch.setattr(
        banner.shutil, "get_terminal_size", lambda default: os.terminal_size((40, 24))
    )
    assert banner.print_banner() is True
    output = capsys.readouterr().out
    assert output.strip()
    assert len(output.strip().splitlines()) == 1


def test_banner_compact_ignores_trailing_blank_lines(
    monkeypatch: pytest.MonkeyPatch, capsys: object, tmp_path: object
) -> None:
    path = tmp_path / "banner.txt"
    path.write_text(
        "wide " * 20 + "\nC      MODEL  | by      Carlos Lurqui\n\n   \n", encoding="utf-8"
    )
    monkeypatch.setattr(banner, "BANNER_PATH", path)
    monkeypatch.setattr(
        banner.shutil, "get_terminal_size", lambda default: os.terminal_size((40, 24))
    )
    assert banner.print_banner() is True
    output = capsys.readouterr().out
    assert output.strip() == "C      MODEL  | by      Carlos Lurqui"


def test_banner_has_no_ansi_sequences(capsys: object) -> None:
    assert banner.print_banner() is True
    assert "\x1b[" not in capsys.readouterr().out
