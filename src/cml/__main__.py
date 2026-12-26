"""Fast entry point for the cml command."""

import sys

_HELP_TEXT = """usage: cml [-h] [--version] [--config PATH] [--json] [--no-color] [--plain]
           [--quiet] [--verbose] [--debug] COMMAND ...

C-Model command-line interface

commands:
  ask          ask a model one question
  chat         interactive terminal chat
  run          run a CM script in a sandbox
  repl         CM read-eval-print loop
  tasks        task and run management
  schedule     schedule management
  daemon       run scheduler and supervisor
  service      manage the user service unit
  models       list installed models
  pull         download a model
  model        model registry operations
  rm           delete a model
  ps           list loaded models
  browser      browser detection and CDP tools
  sandbox      run a command under policy
  experiments  feature flags
  serve        run the loopback API
  doctor       show environment diagnostics
  bench        measure model latency
  install      install the bundled cml binary
  config       show or edit configuration
  status       show system metrics
  temp         show CPU temperature
"""

_COMMANDS = frozenset(_HELP_TEXT.split("commands:")[1].split())


def main(argv: list[str] | None = None) -> int:
    """Run the CLI, handling --version before importing argparse."""
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "--cml-child":
        from .runtime.supervisor import child_main

        return child_main()
    if "--version" in args:
        from . import __version__

        dash = "-" if _ascii_requested() else "\u2014"
        sys.stdout.write(f"cml {__version__} (C-Model) {dash} MIT {dash} Carlos Lurqui\n")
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
