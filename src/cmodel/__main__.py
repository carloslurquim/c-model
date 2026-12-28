"""Fast entry point for the cml command."""

import sys

_HELP_TEXT = """usage: cml [-h] [--version] [--config PATH] [--json] [--no-color] [--plain]
           [--quiet] [--verbose] [--debug] COMMAND ...

C-Model command-line interface

commands:
  ask          ask a model one question; example: cml ask "hello"
  chat         interactive terminal chat; example: cml chat
  run          run a Python script in a sandbox; example: cml run task.py
  repl         (archived) legacy REPL is unavailable
  tasks        task and run management; example: cml tasks list
  schedule     schedule management; example: cml schedule list
  daemon       run scheduler and supervisor; example: cml daemon
  service      (experimental, gated) manage the user systemd unit
  models       list installed models; example: cml models
  pull         download a model; example: cml pull qwen3:1.7b
  model        model registry operations; example: cml model list
  rm           delete a model; example: cml rm old-model
  ps           list loaded models; example: cml ps
  browser      (experimental) browser detection; example: cml browser status
  sandbox      run a command under policy; example: cml sandbox -- ls
  experiments  feature flags; example: cml experiments list
  beta         (Beta) unstable diagnostics; example: cml beta inspect
  serve        (experimental) loopback API; example: cml serve
  doctor       show environment diagnostics; example: cml doctor
  config       show or edit configuration; example: cml config show
  status       show system metrics; example: cml status
  temp         show CPU temperature; example: cml temp
  version      print CLI version; example: cml version --check-github
"""

_COMMANDS = frozenset(_HELP_TEXT.split("commands:")[1].split())


def main(argv: list[str] | None = None) -> int:
    """Run the CLI, handling --version before importing argparse."""
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--cml-child":
        from .runtime.supervisor import child_main

        return child_main()
    if "--version" in args:
        from .version import fast_runtime_version

        if "--json" in args:
            import json

            sys.stdout.write(
                json.dumps(
                    {"ok": True, "command": "version", "data": {"version": fast_runtime_version()},
                     "error": None, "metrics": {}},
                    separators=(",", ":"),
                )
                + "\n"
            )
            return 0
        dash = "-" if _ascii_requested() else "\u2014"
        sys.stdout.write(
            f"cml {fast_runtime_version()} (C-Model) {dash} MIT {dash} Carlos Lurqui\n"
        )
        return 0
    if ("-h" in args or "--help" in args) and not any(arg in _COMMANDS for arg in args):
        sys.stdout.write(_HELP_TEXT)
        return 0
    from .cli.parser import main as parser_main

    return parser_main(args)


def _ascii_requested() -> bool:
    """Return True when output must avoid non-ASCII characters."""
    encoding = (sys.stdout.encoding or "").lower().replace("-", "").replace("_", "")
    if encoding != "utf8":
        return True
    try:
        from os import environ
    except ImportError:
        return False
    return environ.get("CML_ASCII") == "1"


if __name__ == "__main__":
    raise SystemExit(main())
