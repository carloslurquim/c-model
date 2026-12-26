"""Documentation encoding checks."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_documentation_is_utf8_and_has_no_replacement_characters() -> None:
    paths = [ROOT / "README.md", ROOT / "CHANGELOG.md", ROOT / "SECURITY.md"]
    paths.extend(sorted((ROOT / "docs").rglob("*.md")))
    assert paths
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert "\ufffd" not in text, path
