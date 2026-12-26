"""Token kinds and source spans for the CM lexer."""

from __future__ import annotations

from dataclasses import dataclass

KEYWORDS = frozenset(
    {
        "type",
        "task",
        "flow",
        "schedule",
        "let",
        "if",
        "elif",
        "else",
        "while",
        "for",
        "in",
        "match",
        "return",
        "break",
        "continue",
        "try",
        "catch",
        "true",
        "false",
        "none",
        "and",
        "or",
        "not",
        "cron",
        "every",
    }
)


@dataclass(frozen=True, slots=True)
class Token:
    """One lexed token with its source position."""

    kind: str
    value: str
    line: int
    column: int
    span: int = 1
