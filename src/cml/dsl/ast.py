"""CM abstract syntax tree nodes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Node:
    """Base node carrying a source position."""

    line: int
    column: int
    span: int = field(default=1, kw_only=True)


@dataclass(frozen=True, slots=True)
class Literal(Node):
    """A literal value."""

    value: Any = None


@dataclass(frozen=True, slots=True)
class Name(Node):
    """An identifier reference."""

    name: str = ""


@dataclass(frozen=True, slots=True)
class Interpolation(Node):
    """One f-string interpolation with an optional format spec."""

    expression: Any = None
    spec: str = ""


@dataclass(frozen=True, slots=True)
class FString(Node):
    """A formatted string made of text and interpolations."""

    parts: tuple[str | Interpolation, ...] = ()


@dataclass(frozen=True, slots=True)
class Unary(Node):
    """A unary operation."""

    op: str = ""
    operand: Any = None


@dataclass(frozen=True, slots=True)
class Binary(Node):
    """A binary operation."""

    op: str = ""
    left: Any = None
    right: Any = None


@dataclass(frozen=True, slots=True)
class CallArg(Node):
    """A positional or named call argument."""

    value: Any = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class Call(Node):
    """A function or namespace call."""

    func: Any = None
    args: tuple[CallArg, ...] = ()


@dataclass(frozen=True, slots=True)
class Member(Node):
    """A field or namespace member access."""

    object: Any = None
    name: str = ""


@dataclass(frozen=True, slots=True)
class Index(Node):
    """A list or map index access."""

    object: Any = None
    index: Any = None


@dataclass(frozen=True, slots=True)
class ListLit(Node):
    """A list literal."""

    items: tuple[Expr, ...] = ()


@dataclass(frozen=True, slots=True)
class MapLit(Node):
    """A map literal."""

    entries: tuple[tuple[Expr, Expr], ...] = ()


@dataclass(frozen=True, slots=True)
class RecordLit(Node):
    """A nominal record literal."""

    name: str = ""
    fields: tuple[tuple[str, Expr], ...] = ()


@dataclass(frozen=True, slots=True)
class IfExpr(Node):
    """An inline conditional expression."""

    condition: Any = None
    then_block: tuple[Stmt, ...] = ()
    else_block: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class Let(Node):
    """A typed local binding."""

    name: str = ""
    type_name: str = ""
    value: Any = None


@dataclass(frozen=True, slots=True)
class Assign(Node):
    """An assignment to an lvalue."""

    target: Any = None
    value: Any = None


@dataclass(frozen=True, slots=True)
class IfStmt(Node):
    """An if/elif/else statement."""

    branches: tuple[tuple[Expr, tuple[Stmt, ...]], ...] = ()
    else_block: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class While(Node):
    """A while loop."""

    condition: Any = None
    body: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class For(Node):
    """A for loop over an iterable."""

    name: str = ""
    second: str | None = None
    iterable: Any = None
    body: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class Return(Node):
    """A return statement."""

    value: Any = None


@dataclass(frozen=True, slots=True)
class Break(Node):
    """A loop break."""


@dataclass(frozen=True, slots=True)
class Continue(Node):
    """A loop continue."""


@dataclass(frozen=True, slots=True)
class Try(Node):
    """A try/catch statement."""

    body: tuple[Stmt, ...] = ()
    name: str = ""
    handler: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class ExprStmt(Node):
    """An expression statement."""

    value: Any = None


@dataclass(frozen=True, slots=True)
class Param(Node):
    """A typed task parameter with an optional default."""

    name: str = ""
    type_name: str = ""
    default: Any = None


@dataclass(frozen=True, slots=True)
class TaskDecl(Node):
    """A task function declaration."""

    name: str = ""
    params: tuple[Param, ...] = ()
    return_type: str = "void"
    body: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class FlowDecl(Node):
    """A flow declaration."""

    name: str = ""
    body: tuple[Stmt, ...] = ()


@dataclass(frozen=True, slots=True)
class TypeDecl(Node):
    """A nominal record type declaration."""

    name: str = ""
    fields: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class ConstDecl(Node):
    """A typed module constant."""

    name: str = ""
    type_name: str = ""
    value: Any = None


@dataclass(frozen=True, slots=True)
class Schedule(Node):
    """A cron or every schedule expression."""

    kind: str = ""
    value: str = ""


@dataclass(frozen=True, slots=True)
class ScheduleDecl(Node):
    """A named schedule bound to a call."""

    name: str = ""
    schedule: Schedule = field(default_factory=lambda: Schedule(0, 0))
    call: Call = field(default_factory=lambda: Call(0, 0))


@dataclass(frozen=True, slots=True)
class Pragma(Node):
    """A capability pragma."""

    name: str = ""
    args: dict[str, Any] = field(default_factory=dict)


Item = TypeDecl | TaskDecl | FlowDecl | ScheduleDecl | ConstDecl
Expr = (
    Literal
    | Name
    | FString
    | Unary
    | Binary
    | Call
    | Member
    | Index
    | ListLit
    | MapLit
    | RecordLit
    | IfExpr
)
Stmt = Let | Assign | IfStmt | While | For | Return | Break | Continue | Try | ExprStmt


@dataclass(frozen=True, slots=True)
class Program(Node):
    """A parsed CM program."""

    pragmas: tuple[Pragma, ...] = ()
    items: tuple[Item, ...] = ()
