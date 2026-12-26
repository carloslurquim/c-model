"""Command-line entry points for C-Model."""

from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    from .parser import main as parser_main

    return parser_main(argv)
