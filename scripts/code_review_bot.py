#!/usr/bin/env python3
"""Dependency-free GitHub pull request code review bot."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / ".github" / "code-review-bot.toml"
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_SEVERITIES = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True, slots=True)
class AddedLine:
    path: str
    number: int
    text: str


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    severity: str
    pattern: re.Pattern[str]
    message: str


@dataclass(frozen=True, slots=True)
class Config:
    marker: str
    max_findings: int
    max_diff_bytes: int
    ignore_marker: str
    ignore_paths: tuple[str, ...]
    fail_on_high: bool
    rules: tuple[Rule, ...]


@dataclass(frozen=True, slots=True)
class Finding:
    severity: str
    rule: str
    path: str
    line: int
    message: str


def load_config(path: Path = DEFAULT_CONFIG) -> Config:
    """Load and validate the bot configuration."""
    data: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    bot = data["bot"]
    rules = []
    for item in data.get("rules", []):
        severity = str(item["severity"])
        if severity not in _SEVERITIES:
            raise ValueError(f"unknown severity: {severity}")
        rules.append(
            Rule(
                str(item["id"]),
                severity,
                re.compile(str(item["pattern"])),
                str(item["message"]),
            )
        )
    return Config(
        marker=str(bot["marker"]),
        max_findings=int(bot["max_findings"]),
        max_diff_bytes=int(bot["max_diff_bytes"]),
        ignore_marker=str(bot["ignore_marker"]),
        ignore_paths=tuple(str(item) for item in bot.get("ignore_paths", [])),
        fail_on_high=bool(bot["fail_on_high"]),
        rules=tuple(rules),
    )


def _ignored(path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


def parse_diff(text: str, ignore_paths: tuple[str, ...]) -> tuple[list[AddedLine], set[str]]:
    """Extract added lines and changed code files from a unified diff."""
    added: list[AddedLine] = []
    files: set[str] = set()
    path = ""
    line_number = 0
    for line in text.splitlines():
        if line.startswith("+++ "):
            raw = line[4:].strip()
            path = "" if raw == "/dev/null" else raw.removeprefix("b/")
        elif line.startswith("@@ "):
            match = _HUNK.match(line)
            if match is not None:
                line_number = int(match.group(1))
        elif not path or line.startswith("\\"):
            continue
        elif line.startswith("+"):
            if not _ignored(path, ignore_paths):
                files.add(path)
                added.append(AddedLine(path, line_number, line[1:]))
            line_number += 1
        elif line.startswith("-"):
            continue
        elif line.startswith(" "):
            line_number += 1
    return added, files


def find_findings(added: list[AddedLine], config: Config) -> list[Finding]:
    """Match configured rules against added code lines."""
    findings: list[Finding] = []
    for item in added:
        if config.ignore_marker and config.ignore_marker in item.text:
            continue
        for rule in config.rules:
            if rule.pattern.search(item.text):
                findings.append(
                    Finding(rule.severity, rule.id, item.path, item.number, rule.message)
                )
                break
    findings.sort(key=lambda item: (-_SEVERITIES[item.severity], item.path, item.line))
    return findings[: config.max_findings]


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_comment(
    findings: list[Finding], file_count: int, config: Config, *, skipped: bool = False
) -> str:
    """Render one idempotent Markdown comment."""
    lines = [config.marker, "## Code review", ""]
    if skipped:
        lines.append(f"Diff is larger than {config.max_diff_bytes} bytes; review was skipped.")
    else:
        lines.append(f"Scanned {file_count} changed code files.")
        lines.append("")
        if findings:
            lines.extend(["| Severity | Rule | Location | Note |", "| --- | --- | --- | --- |"])
            for item in findings:
                location = f"`{_cell(item.path)}:{item.line}`"
                lines.append(
                    f"| {_cell(item.severity)} | {_cell(item.rule)} | {location} "
                    f"| {_cell(item.message)} |"
                )
        else:
            lines.append("No configured issues found.")
    lines.extend(
        ["", "Automated checks are advisory. A human review is still required.", ""]
    )
    return "\n".join(lines)


def _api_url(base: str, repository: str, suffix: str) -> str:
    owner, name = repository.split("/", 1)
    return f"{base}/repos/{quote(owner, safe='')}/{quote(name, safe='')}/{suffix}"


def _request(
    method: str,
    url: str,
    token: str,
    *,
    payload: dict[str, str] | None = None,
    accept: str = "application/vnd.github+json",
) -> bytes:
    if not url.startswith("https://"):
        raise ValueError("GitHub API URL must use HTTPS")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "c-model-code-review-bot",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read()


def _pull_number(event_path: str) -> int:
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    number = int(event["pull_request"]["number"])
    if number < 1:
        raise ValueError("invalid pull request number")
    return number


def _post_comment(url: str, token: str, body: str, marker: str) -> None:
    raw = _request("GET", f"{url}?per_page=100", token)
    comments = json.loads(raw)
    for comment in comments if isinstance(comments, list) else []:
        if marker in str(comment.get("body", "")):
            _request(
                "PATCH",
                f"{url.rsplit('/', 1)[0]}/comments/{int(comment['id'])}",
                token,
                payload={"body": body},
            )
            return
    _request("POST", url, token, payload={"body": body})


def main() -> int:
    """Run one review and post or update a single PR comment."""
    try:
        config = load_config(Path(os.environ.get("CODE_REVIEW_CONFIG", str(DEFAULT_CONFIG))))
        token = os.environ.get("GITHUB_TOKEN", "")
        repository = os.environ.get("GITHUB_REPOSITORY", "")
        event_path = os.environ.get("GITHUB_EVENT_PATH", "")
        base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
        if not token or not repository or "/" not in repository or not event_path:
            raise ValueError("missing GitHub review context")
        number = _pull_number(event_path)
        diff_url = _api_url(base, repository, f"pulls/{number}")
        raw_diff = _request("GET", diff_url, token, accept="application/vnd.github.v3.diff")
        findings: list[Finding] = []
        if len(raw_diff) > config.max_diff_bytes:
            body = render_comment([], 0, config, skipped=True)
        else:
            added, files = parse_diff(
                raw_diff.decode("utf-8", errors="replace"), config.ignore_paths
            )
            findings = find_findings(added, config)
            body = render_comment(findings, len(files), config)
        comments_url = _api_url(base, repository, f"issues/{number}/comments")
        _post_comment(comments_url, token, body, config.marker)
        if config.fail_on_high and any(
            item.severity == "high" for item in findings
        ):
            return 1
        return 0
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            print("code review bot skipped: token cannot access GitHub", file=sys.stderr)
            return 0
        print(f"code review bot HTTP error: {exc.code}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError) as exc:
        print(f"code review bot error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
