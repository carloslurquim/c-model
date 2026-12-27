"""Tests for the dependency-free code review bot."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.code_review_bot import (
    _api_url,
    _request,
    find_findings,
    load_config,
    parse_diff,
    render_comment,
)

ROOT = Path(__file__).resolve().parent.parent
DIFF = """diff --git a/src/demo.py b/src/demo.py
--- a/src/demo.py
+++ b/src/demo.py
@@ -1,2 +1,5 @@
 old
+subprocess.run("ls", shell=True)
+breakpoint()  # code-review-ignore
diff --git a/docs/readme.md b/docs/readme.md
--- a/docs/readme.md
+++ b/docs/readme.md
@@ -1 +1,2 @@
 text
+breakpoint()
"""


def test_config_rules_are_loaded() -> None:
    config = load_config(ROOT / ".github" / "code-review-bot.toml")
    assert config.rules
    assert config.fail_on_high


def test_findings_ignore_configured_paths_and_marked_lines() -> None:
    config = load_config(ROOT / ".github" / "code-review-bot.toml")
    added, files = parse_diff(DIFF, config.ignore_paths)
    findings = find_findings(added, config)
    assert files == {"src/demo.py"}
    assert [(item.rule, item.line) for item in findings] == [("shell-injection", 2)]


def test_comment_has_marker_and_no_findings_message() -> None:
    config = load_config(ROOT / ".github" / "code-review-bot.toml")
    body = render_comment([], 0, config)
    assert body.startswith(config.marker)
    assert "No configured issues found" in body


def test_api_url_requires_https() -> None:
    assert _api_url("https://api.github.com", "o/r", "pulls/3") == (
        "https://api.github.com/repos/o/r/pulls/3"
    )
    with pytest.raises(ValueError):
        _request("GET", "http://api.github.com", "token")
