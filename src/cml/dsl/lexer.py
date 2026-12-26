"""Hand-written CM lexer with byte budgets and typed diagnostics."""

from __future__ import annotations

from ..errors import CmError, SourceLocation
from .tokens import KEYWORDS, Token

_SYMBOLS = (
    "<=",
    ">=",
    "==",
    "!=",
    "->",
    "+",
    "-",
    "*",
    "/",
    "%",
    "<",
    ">",
    "=",
    "(",
    ")",
    "{",
    "}",
    "[",
    "]",
    ",",
    ":",
    ".",
    "@",
)
_MAX_FILE_BYTES = 512 * 1024


def _error(path: str, line: int, column: int, span: int, code: str, message: str) -> CmError:
    """Build a located CM error."""
    return CmError(
        code,
        message,
        location=SourceLocation(path, line, column, span),
    )


def tokenize(source: str, path: str = "<memory>") -> list[Token]:
    """Tokenize CM source, raising CM-E101 or CM-E102 on invalid input."""
    if len(source.encode("utf-8")) > _MAX_FILE_BYTES:
        raise _error(path, 1, 1, 1, "CM-E101", "source exceeds 512 KiB")
    tokens: list[Token] = []
    line = 1
    column = 1
    index = 0
    length = len(source)
    while index < length:
        char = source[index]
        if char == "\n":
            tokens.append(Token("NEWLINE", "\\n", line, column))
            index += 1
            line += 1
            column = 1
            continue
        if char.isspace():
            index += 1
            column += 1
            continue
        if char == "#":
            while index < length and source[index] != "\n":
                index += 1
                column += 1
            continue
        if char.isalpha() or char == "_":
            start = index
            start_column = column
            while index < length and (source[index].isalnum() or source[index] == "_"):
                index += 1
                column += 1
            word = source[start:index]
            kind = word.upper() if word in KEYWORDS else "IDENT"
            if word in {"true", "false", "none"}:
                kind = "LITERAL"
            tokens.append(Token(kind, word, line, start_column, len(word)))
            continue
        if char.isdigit():
            start = index
            start_column = column
            while index < length and source[index].isdigit():
                index += 1
                column += 1
            kind = "INT"
            if index < length and source[index] == ".":
                index += 1
                column += 1
                while index < length and source[index].isdigit():
                    index += 1
                    column += 1
                kind = "FLOAT"
            if index < length and source[index] == ".":
                raise _error(path, line, column, 1, "CM-E101", "invalid number")
            tokens.append(Token(kind, source[start:index], line, start_column, index - start))
            continue
        if char in {'"', "'"}:
            quote = char
            start = index
            start_column = column
            index += 1
            column += 1
            escaped = False
            while index < length:
                current = source[index]
                if current == "\n" and not escaped:
                    raise _error(path, line, column, 1, "CM-E102", "unterminated string")
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == quote:
                    index += 1
                    column += 1
                    text = source[start + 1 : index - 1]
                    kind = (
                        "FSTRING"
                        if quote == '"' and start > 0 and source[start - 1] == "f"
                        else "STRING"
                    )
                    if kind == "FSTRING":
                        tokens.pop()
                    tokens.append(Token(kind, text, line, start_column, index - start))
                    break
                index += 1
                column += 1
            else:
                raise _error(path, line, start_column, 1, "CM-E102", "unterminated string")
            continue
        matched = next((symbol for symbol in _SYMBOLS if source.startswith(symbol, index)), None)
        if matched is None:
            raise _error(path, line, column, 1, "CM-E101", f"invalid character {char!r}")
        tokens.append(Token(matched, matched, line, column, len(matched)))
        index += len(matched)
        column += len(matched)
    tokens.append(Token("EOF", "", line, column))
    return tokens
