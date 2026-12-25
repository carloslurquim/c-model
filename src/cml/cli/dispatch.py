"""Lazy command dispatch for C-Model."""

from __future__ import annotations

import importlib
import os
import sys
from argparse import Namespace
from types import ModuleType

from ..app import RuntimeContext, build_context
from ..errors import EXIT_INTERRUPTED, EXIT_USAGE, LLM_EXIT_CODES, CmlError
from ..logging import configure_logging, log_event
from ..paths import ensure_dirs

_COMMANDS = {
    "ask": "ask",
    "chat": "chat",
    "run": "run",
    "repl": "repl",
    "tasks": "tasks",
    "schedule": "tasks",
    "daemon": "tasks",
    "service": "install",
    "models": "models",
    "pull": "pull",
    "model": "models",
    "rm": "models",
    "ps": "models",
    "browser": "browser",
    "sandbox": "sandbox",
    "experiments": "experiments",
    "serve": "serve",
    "doctor": "doctor",
    "bench": "bench",
    "install": "install",
    "config": "doctor",
    "status": "doctor",
    "temp": "doctor",
}


def _load(module_name: str) -> ModuleType | None:
    """Import a command module only when it is needed."""
    try:
        return importlib.import_module(f"{__package__}.commands.{module_name}")
    except ModuleNotFoundError:
        return None


def _exit_code(exc: CmlError) -> int:
    """Map a typed error code to the documented CLI exit code."""
    return LLM_EXIT_CODES.get(exc.code, exc.exit_code)


def dispatch(args: Namespace) -> int:
    """Dispatch to a command module with an explicit runtime context."""
    if not args.command:
        if sys.stdout.isatty():
            sys.stderr.write("cml: TUI is available in a later milestone\n")
            return EXIT_USAGE
        sys.stdout.write("cml: use 'cml --help' for commands\n")
        return 0
    module = _load(_COMMANDS.get(args.command, args.command))
    if module is None:
        sys.stderr.write(f"cml: command '{args.command}' is available in a later milestone\n")
        return EXIT_USAGE
    try:
        context: RuntimeContext = build_context(args, os.environ)
        ensure_dirs(context.paths)
        logger = configure_logging(
            context.paths.log_file, debug=bool(getattr(args, "debug", False))
        )
        log_event(logger, "command", command=args.command)
        run = module.run
        return int(run(args, context))
    except KeyboardInterrupt:
        sys.stderr.write("\n")
        return EXIT_INTERRUPTED
    except CmlError as exc:
        sys.stderr.write(f"cml: {exc}\n")
        if exc.note:
            sys.stderr.write(f"note: {exc.note}\n")
        return _exit_code(exc)
