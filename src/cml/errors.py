"""Typed error taxonomy and exit codes for C-Model."""

from __future__ import annotations

from dataclasses import dataclass

type ErrorCode = str

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_NOT_FOUND = 2
EXIT_ENVIRONMENT = 3
EXIT_RUNTIME = 4
EXIT_LIMIT = 5
EXIT_PERMISSION = 6
EXIT_INTERRUPTED = 130

LLM_EXIT_CODES: dict[ErrorCode, int] = {
    "CML-LLM-001": EXIT_ENVIRONMENT,
    "CML-LLM-002": EXIT_NOT_FOUND,
    "CML-LLM-003": EXIT_RUNTIME,
    "CML-LLM-004": EXIT_RUNTIME,
}


@dataclass(frozen=True, slots=True)
class SourceLocation:
    """A location in a source file."""

    path: str
    line: int
    column: int
    span: int = 1


class CmlError(Exception):
    """Base class for all C-Model errors."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        exit_code: int = EXIT_RUNTIME,
        location: SourceLocation | None = None,
        note: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code
        self.location = location
        self.note = note

    def __str__(self) -> str:
        """Return a concise one-line error description."""
        return f"error[{self.code}]: {self.message}"


class ConfigError(CmlError):
    """A configuration file or environment error."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        key: str | None = None,
        accepted: str | None = None,
    ) -> None:
        note = key if accepted is None else f"{key}; accepted: {accepted}"
        super().__init__(code, message, exit_code=EXIT_USAGE, note=note)
        self.key = key
        self.accepted = accepted


class LlmError(CmlError):
    """An LLM client, model, or structured-output error."""

    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(code, message, exit_code=LLM_EXIT_CODES[code])
