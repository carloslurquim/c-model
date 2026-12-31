"""Documentation encoding checks."""

from __future__ import annotations

from tests.support import ROOT


def test_documentation_is_utf8_and_has_no_replacement_characters() -> None:
    paths = [ROOT / "README.md", ROOT / "CHANGELOG.md", ROOT / "SECURITY.md"]
    paths.extend(sorted((ROOT / "docs").rglob("*.md")))
    assert paths
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "\ufffd" not in text, path


def test_scheduler_docs_match_short_interval_validation() -> None:
    text = (ROOT / "docs" / "scheduler.md").read_text(encoding="utf-8")
    assert "shorter than 60 seconds are rejected" in text
    assert "raised to 60 seconds" not in text
