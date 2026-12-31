# Code review bot

C-Model includes a free, dependency-free pull request review bot. It runs on
GitHub Actions with the built-in GitHub token. No paid plan, external service,
API key, or extra secret is required.

The workflow uses `pull_request` and checks out the trusted base commit. Fork
pull requests receive a read-only token, so the bot skips posting comments when
comment permissions are unavailable.

## What it checks

The bot reads added lines from the pull request diff and reports configured
patterns: debuggers, `shell=True`, hard-coded credentials, destructive shell
commands, and temporary markers. It posts one comment per pull request and
updates that comment on later pushes. A high-severity finding fails the check.

The bot never runs pull request code, never checks out the pull request head,
and never receives secrets beyond the short-lived GitHub token. Diff data is
handled as text, never evaluated or executed.

## Configuration

Edit `.github/code-review-bot.toml`:

| Setting | Meaning |
| --- | --- |
| `marker` | Hidden HTML marker used to find and update the bot comment. |
| `max_findings` | Maximum findings reported in one comment. |
| `max_diff_bytes` | Larger diffs are skipped instead of parsed. |
| `ignore_marker` | Add this text to an added line to suppress one finding. |
| `ignore_paths` | Glob patterns for files excluded from review. |
| `fail_on_high` | Fail the check when a high-severity rule matches. |

Each `[[rules]]` entry has an `id`, a `severity` (`low`, `medium`, or `high`),
a Python regular expression `pattern`, and a short `message`. Python regular
expressions are matched against added lines only.

## Workflow

`.github/workflows/code-review.yml` uses `pull_request_target` so the bot can
comment on fork pull requests. It checks out only the default branch with
`persist-credentials: false` and runs only the reviewed, committed bot script.
The workflow has `contents: read` and `pull-requests: write` permissions, uses
a pinned checkout action, and a five-minute timeout.

Automated review is advisory. A human reviewer remains responsible for
correctness, design, and merge decisions.
