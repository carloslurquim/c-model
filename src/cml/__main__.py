"""Fast entry point for the cml command."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    """Run the CLI, handling --version before importing argparse."""
    args = sys.argv[1:] if argv is None else argv
    if "--version" in args:
        from . import __version__

        dash = "-" if _ascii_requested() else "\u2014"
        sys.stdout.write(f"cml {__version__} (C-Model) {dash} MIT {dash} Carlos Lurqui\n")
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
