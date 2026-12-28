"""Lazy command dispatch for C-Model."""

from __future__ import annotations

import importlib
import os
import sys
import traceback
from argparse import Namespace
from types import ModuleType

from ..app import RuntimeContext, build_context
from ..errors import EXIT_CODES, EXIT_INTERRUPTED, EXIT_USAGE, CmlError
from ..logging import configure_logging, log_event
from ..paths import ensure_dirs
from ..version import fast_runtime_version
from . import style
from .output import emit_json, json_error

_COMMANDS = {
    "ask": "ask",
    "chat": "chat",
    "run": "run",
    "repl": "run",
    "tasks": "tasks",
    "schedule": "tasks",
    "daemon": "tasks",
    "service": "tasks",
    "models": "models",
    "pull": "pull",
    "model": "models",
    "rm": "models",
    "ps": "models",
    "browser": "browser",
    "sandbox": "sandbox",
    "experiments": "experiments",
    "beta": "beta",
    "serve": "serve",
    "doctor": "doctor",
    "config": "config",
    "status": "status",
    "temp": "doctor",
    "version": "version",
}


def _load(module_name: str) -> ModuleType | None:
    """Import a command module only when it is needed."""
    try:
        return importlib.import_module(f"{__package__}.commands.{module_name}")
    except ModuleNotFoundError:
        return None


def _exit_code(exc: CmlError) -> int:
    """Map a typed error code to the documented CLI exit code."""
    return EXIT_CODES.get(exc.code, exc.exit_code)


def _debug(args: Namespace) -> bool:
    """Return True when debug output is requested."""
    return bool(getattr(args, "debug", False)) or os.environ.get("CML_DEBUG") == "1"


def dispatch(args: Namespace) -> int:
    """Dispatch to a command module with an explicit runtime context."""
    style.configure(args)
    as_json = bool(getattr(args, "json", False))
    if args.command == "version":
        from .commands.version import run as version_run

        return version_run(args)
    if args.command == "status":
        from .commands.status import run as status_run

        return status_run(args)
    if args.command == "temp":
        from .commands import doctor

        temp_args = Namespace(**vars(args))
        temp_args.json = getattr(args, "json", False)
        return doctor.run(temp_args, build_context(args, os.environ))
    if not args.command:
        if as_json:
            emit_json("cml", data={"version": fast_runtime_version()})
            return 0
        from .commands.welcome import run as welcome_run

        return welcome_run(args)
    module = _load(_COMMANDS.get(args.command, args.command))
    if module is None:
        sys.stderr.write(f"cml: command '{args.command}' is available in a later milestone\n")
        return EXIT_USAGE
    try:
        create_config = not (
            args.command == "config" and getattr(args, "action", None) in {"path", "show"}
        )
        context: RuntimeContext = build_context(args, os.environ, create_config=create_config)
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
        if as_json:
            emit_json(
                str(args.command or "cml"), error=json_error(exc.code, exc.message, note=exc.note)
            )
            return _exit_code(exc)
        if _debug(args):
            traceback.print_exc(file=sys.stderr)
        style.print_error(exc.code, exc.message)
        if exc.note:
            style.console(stderr=True).print(style.dim(f"note: {exc.note}"))
        return _exit_code(exc)
    except Exception as exc:
        if as_json:
            emit_json(str(args.command or "cml"), error=json_error("CML-EX-001", str(exc)))
            return EXIT_CODES["CML-EX-001"]
        if _debug(args):
            traceback.print_exc(file=sys.stderr)
        style.print_error("CML-EX-001", str(exc))
        return EXIT_CODES["CML-EX-001"]
