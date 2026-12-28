"""Argparse-only CLI parser with no heavy imports."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import NoReturn

from .. import __version__


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that uses the documented usage exit code."""

    def error(self, message: str) -> NoReturn:
        """Print usage and exit with status 1."""
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def _common(subparser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """Allow global output flags after a command as well as before it."""
    subparser.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    subparser.add_argument("--no-color", action="store_true", default=argparse.SUPPRESS)
    subparser.add_argument("--plain", action="store_true", default=argparse.SUPPRESS)
    subparser.add_argument("--quiet", action="store_true", default=argparse.SUPPRESS)
    subparser.add_argument("--verbose", action="store_true", default=argparse.SUPPRESS)
    subparser.add_argument("--debug", action="store_true", default=argparse.SUPPRESS)
    return subparser


def build_parser() -> argparse.ArgumentParser:
    """Build the complete command parser using only argparse."""
    parser = _Parser(prog="cml", description="C-Model command-line interface", add_help=False)
    parser.add_argument("-h", "--help", action="help", help="show help and exit")
    parser.add_argument(
        "--version",
        action="version",
        version=f"cml {__version__} (C-Model) \u2014 MIT \u2014 Carlos Lurqui",
    )
    parser.add_argument("--config", metavar="PATH", help="configuration file")
    parser.add_argument("--json", action="store_true", help="emit stable JSON")
    parser.add_argument("--no-color", action="store_true", help="disable color")
    parser.add_argument("--plain", action="store_true", help="plain text output")
    parser.add_argument("--quiet", action="store_true", help="reduce output")
    parser.add_argument("--verbose", action="store_true", help="increase output")
    parser.add_argument("--debug", action="store_true", help="debug output")

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    ask = _common(
        subparsers.add_parser("ask", help='ask a model one question; example: cml ask "hello"')
    )
    ask.add_argument("prompt")
    ask.add_argument("--model")
    ask.add_argument("--system")
    ask.add_argument("--max", type=int, dest="max_tokens")
    ask.add_argument("--think", action=argparse.BooleanOptionalAction, default=None)
    ask.add_argument("--stream", action=argparse.BooleanOptionalAction, default=None)
    ask.add_argument("--json-schema", metavar="FILE")

    chat = _common(
        subparsers.add_parser("chat", help="interactive terminal chat; example: cml chat")
    )
    chat.add_argument("--model")

    run = _common(
        subparsers.add_parser(
            "run", help="run a Python script in a sandbox; example: cml run task.py"
        )
    )
    run.add_argument("path")
    run.add_argument("--arg", action="append", default=[], metavar="K=V")
    run.add_argument("--strict-sandbox", action="store_true", default=argparse.SUPPRESS)
    run.add_argument("--timeout", type=float)

    _common(subparsers.add_parser("repl", help="(archived) legacy REPL is unavailable"))

    tasks = _common(
        subparsers.add_parser(
            "tasks", help="task and run management; example: cml tasks list"
        )
    )
    task_actions = tasks.add_subparsers(dest="action")
    _common(task_actions.add_parser("list", help="list execution runs"))
    _common(task_actions.add_parser("definitions", help="list scheduled task definitions"))
    for action in ("show", "logs", "cancel", "retry"):
        child = _common(task_actions.add_parser(action))
        child.add_argument("id")

    schedule = _common(
        subparsers.add_parser(
            "schedule", help="schedule management; example: cml schedule list"
        )
    )
    schedule_actions = schedule.add_subparsers(dest="action")
    _common(schedule_actions.add_parser("list"))
    add = _common(schedule_actions.add_parser("add"))
    add.add_argument("path")
    schedule_group = add.add_mutually_exclusive_group(required=True)
    schedule_group.add_argument("--every")
    schedule_group.add_argument("--cron")
    for action in ("remove", "enable", "disable"):
        child = _common(schedule_actions.add_parser(action))
        child.add_argument("name")

    daemon = _common(
        subparsers.add_parser(
            "daemon", help="run scheduler and supervisor; example: cml daemon"
        )
    )
    daemon.add_argument("--detach", action="store_true")

    service = _common(
        subparsers.add_parser(
            "service", help="(experimental, gated) manage the user systemd unit"
        )
    )
    service_actions = service.add_subparsers(dest="action")
    for action in ("generate", "install", "enable", "start", "uninstall"):
        _common(service_actions.add_parser(action))

    models = _common(
        subparsers.add_parser("models", help="list installed models; example: cml models")
    )
    pull = _common(
        subparsers.add_parser("pull", help="download a model; example: cml pull qwen3:1.7b")
    )
    pull.add_argument("model")
    model = _common(
        subparsers.add_parser(
            "model", help="model registry operations; example: cml model list"
        )
    )
    model_actions = model.add_subparsers(dest="action")
    show = _common(model_actions.add_parser("show"))
    show.add_argument("name")
    for action in ("list", "ps"):
        _common(model_actions.add_parser(action))
    copy_model = _common(model_actions.add_parser("copy"))
    copy_model.add_argument("source")
    copy_model.add_argument("destination")
    registry_actions = models.add_subparsers(dest="action")
    _common(registry_actions.add_parser("list"))
    registry_show = _common(registry_actions.add_parser("show"))
    registry_show.add_argument("name")
    registry_rm = _common(registry_actions.add_parser("rm"))
    registry_rm.add_argument("name")
    _common(registry_actions.add_parser("ps"))
    registry_copy = _common(registry_actions.add_parser("copy"))
    registry_copy.add_argument("source")
    registry_copy.add_argument("destination")
    rm = _common(subparsers.add_parser("rm", help="delete a model; example: cml rm old-model"))
    rm.add_argument("model")
    _common(subparsers.add_parser("ps", help="list loaded models; example: cml ps"))

    browser = _common(
        subparsers.add_parser(
            "browser", help="(experimental) browser detection; example: cml browser status"
        )
    )
    browser_actions = browser.add_subparsers(dest="action")
    _common(browser_actions.add_parser("install"))
    _common(browser_actions.add_parser("status"))
    open_browser = _common(browser_actions.add_parser("open"))
    open_browser.add_argument("url")
    screenshot = _common(browser_actions.add_parser("screenshot"))
    screenshot.add_argument("url")
    screenshot.add_argument("path")

    sandbox = _common(
        subparsers.add_parser(
            "sandbox", help="run a command under policy; example: cml sandbox -- ls"
        )
    )
    sandbox.add_argument("--read", action="append", default=[], metavar="DIR")
    sandbox.add_argument("--write", action="append", default=[], metavar="DIR")
    sandbox.add_argument("--net", action="store_true")
    sandbox.add_argument("--exec", action="store_true")
    sandbox.add_argument(
        "--timeout", type=float, help="timeout in seconds; exit status 5 on expiry"
    )
    sandbox.add_argument("--env", action="append", default=[], metavar="NAME")
    sandbox.add_argument("argv", nargs=argparse.REMAINDER)

    experiments = _common(
        subparsers.add_parser(
            "experiments", help="feature flags; example: cml experiments list"
        )
    )
    experiment_actions = experiments.add_subparsers(dest="action")
    _common(experiment_actions.add_parser("list"))
    _common(experiment_actions.add_parser("show", help="show effective feature flags"))
    for action in ("enable", "disable"):
        child = _common(experiment_actions.add_parser(action))
        child.add_argument("name")

    beta = _common(
        subparsers.add_parser("beta", help="(Beta) unstable diagnostics; example: cml beta inspect")
    )
    _common(beta.add_subparsers(dest="action").add_parser("inspect"))

    serve = _common(
        subparsers.add_parser("serve", help="(experimental) loopback API; example: cml serve")
    )
    serve.add_argument("--port", type=int)
    serve.add_argument("--socket", metavar="PATH")

    doctor = _common(
        subparsers.add_parser(
            "doctor", help="show environment diagnostics; example: cml doctor"
        )
    )
    doctor.add_argument("--perf", action="store_true")

    config = _common(
        subparsers.add_parser(
            "config", help="show or edit configuration; example: cml config show"
        )
    )
    config_actions = config.add_subparsers(dest="action")
    _common(config_actions.add_parser("path"))
    _common(config_actions.add_parser("show"))
    _common(config_actions.add_parser("edit"))

    _common(subparsers.add_parser("status", help="show system metrics; example: cml status"))
    _common(subparsers.add_parser("temp", help="show CPU temperature; example: cml temp"))
    version = _common(
        subparsers.add_parser(
            "version",
            help="print CLI version; example: cml version --check-github",
        )
    )
    version.add_argument(
        "--check-github", action="store_true", help="check the latest GitHub release"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and dispatch the selected command."""
    raw = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(raw)
    from .dispatch import dispatch

    return dispatch(args)
