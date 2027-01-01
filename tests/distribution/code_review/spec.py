"""Tests for the dependency-free code review bot."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.code_review_bot import (
    _api_url,
    _post_comment,
    _request,
    find_findings,
    load_config,
    parse_diff,
    render_comment,
)
from tests.support import ROOT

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


def test_workflow_uses_pull_request_and_trusted_checkout() -> None:
    workflow = (ROOT / ".github" / "workflows" / "code-review.yml").read_text(encoding="utf-8")
    assert "pull_request_target" not in workflow
    assert "pull_request:" in workflow
    assert "ref: ${{ github.event.pull_request.base.sha }}" in workflow
    assert "persist-credentials: false" in workflow
    assert Path(".github/workflows/code-review.yml").exists()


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


def test_post_comment_updates_existing_issue_comment(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, str, dict[str, str] | None]] = []
    comment_url = _api_url("https://api.github.com", "o/r", "issues/18/comments")

    def fake_request(
        method: str,
        url: str,
        token: str,
        *,
        payload: dict[str, str] | None = None,
        accept: str = "application/vnd.github+json",
    ) -> bytes:
        calls.append((method, url, payload))
        return (
            b'[{"id": 7, "body": "<!-- c-model-code-review-bot --> old", '
            b'"url": "https://api.github.com/repos/o/r/issues/comments/7"}]'
        )

    monkeypatch.setattr("scripts.code_review_bot._request", fake_request)
    marker = "<!-- c-model-code-review-bot -->"
    _post_comment(comment_url, "token", f"{marker} new", marker)
    assert calls == [
        ("GET", f"{comment_url}?per_page=100", None),
        (
            "PATCH",
            "https://api.github.com/repos/o/r/issues/comments/7",
            {"body": "<!-- c-model-code-review-bot --> new"},
        ),
    ]


@pytest.mark.parametrize(
    ("line", "rule"),
    [
        ('api_key = "abcdefghijklmnop"', "hardcoded-secret"),
        ("password: 'hunter2password'", "hardcoded-secret"),
        ('token = "ghp_abcdefghijklmnopqrstuvwxyz"', "hardcoded-secret"),
        ("Authorization: Bearer ghp_abcdefghijklmnopqrstuvwxyz", "bearer-token"),
        ("key = '-----BEGIN RSA PRIVATE KEY-----'", "private-key"),
    ],
)
def test_secret_rules_detect_representative_credentials(line: str, rule: str) -> None:
    config = load_config(ROOT / ".github" / "code-review-bot.toml")
    matched = [item.id for item in config.rules if item.pattern.search(line)]
    assert rule in matched


@pytest.mark.parametrize(
    "line",
    [
        "api_key = getenv('API_KEY')",
        'api_key = "short"',
        "Authorization: Bearer <token>",
        "key = '-----BEGIN PUBLIC KEY-----'",
    ],
)
def test_secret_rules_avoid_common_false_positives(line: str) -> None:
    config = load_config(ROOT / ".github" / "code-review-bot.toml")
    matched = [
        item.id
        for item in config.rules
        if item.id in {"hardcoded-secret", "bearer-token", "private-key"}
        and item.pattern.search(line)
    ]
    assert matched == []


def test_bot_reports_detected_secret_in_added_diff() -> None:
    config = load_config(ROOT / ".github" / "code-review-bot.toml")
    diff = (
        "diff --git a/src/demo.py b/src/demo.py\n"
        "--- a/src/demo.py\n"
        "+++ b/src/demo.py\n"
        "@@ -1 +1,2 @@\n"
        " old\n"
        '+api_key = "abcdefghijklmnop"\n'
    )
    added, _ = parse_diff(diff, config.ignore_paths)
    findings = find_findings(added, config)
    assert [item.rule for item in findings] == ["hardcoded-secret"]
    assert "hardcoded-secret" in render_comment(findings, 1, config)
