"""Shallow CM type checker and static capability validation."""

from __future__ import annotations

from ..errors import CmError, SourceLocation
from ..sandbox.policy import CapabilitySet
from . import ast

_NAMESPACES = frozenset(
    {
        "sys",
        "fs",
        "net",
        "llm",
        "jobs",
        "time",
        "json",
        "notify",
        "store",
        "env",
        "browser",
        "str",
        "math",
    }
)
_GLOBALS = frozenset(
    {"or_else", "len", "str", "int", "float", "bool", "min", "max", "abs", "round", "floor", "ceil"}
)
_CAPS = {
    "sys.exec": "exec",
    "fs.read_text": "fs_read",
    "fs.exists": "fs_read",
    "fs.list_dir": "fs_read",
    "fs.stat": "fs_read",
    "fs.write_text": "fs_write",
    "fs.append_text": "fs_write",
    "fs.mkdir_p": "fs_write",
    "net.get": "net",
    "net.post_json": "net",
    "llm.ask": "llm",
    "llm.chat": "llm",
    "llm.models": "llm",
    "llm.pull": "llm",
    "env.get": "env_read",
    "store.get": "store",
    "store.set": "store",
    "store.delete": "store",
}
_CAP_ERRORS = {
    "fs_read": "CM-E401",
    "fs_write": "CM-E401",
    "net": "CM-E402",
    "llm": "CM-E403",
    "exec": "CM-E404",
    "env_read": "CM-E405",
    "browser": "CM-E406",
}


class Checker:
    """Walk a program and check names, obvious types, and capabilities."""

    def __init__(self, program: ast.Program, policy: CapabilitySet) -> None:
        self.program = program
        self.policy = policy
        self.types: dict[str, str] = {}
        self.tasks: dict[str, ast.TaskDecl] = {}
        self.records: dict[str, tuple[tuple[str, str], ...]] = {}
        self.flows: set[str] = set()
        for item in program.items:
            if isinstance(item, ast.TaskDecl):
                self.tasks[item.name] = item
                self.types[item.name] = item.return_type
            elif isinstance(item, ast.FlowDecl):
                self.types[item.name] = "void"
                self.flows.add(item.name)
            elif isinstance(item, ast.ConstDecl):
                self.types[item.name] = item.type_name
            elif isinstance(item, ast.TypeDecl):
                self.records[item.name] = item.fields

    def _error(self, node: ast.Node, code: str, message: str) -> CmError:
        return CmError(
            code,
            message,
            location=SourceLocation("<script>", node.line, node.column, node.span),
        )

    def check(self) -> None:
        """Validate all program items."""
        for item in self.program.items:
            if isinstance(item, ast.TaskDecl):
                self._task(item)
            elif isinstance(item, ast.FlowDecl):
                self._block(item.body, dict(self.types))
            elif isinstance(item, ast.ConstDecl):
                self._expression(item.value, dict(self.types))
            elif isinstance(item, ast.ScheduleDecl):
                self._expression(item.call, dict(self.types))

    def _task(self, task: ast.TaskDecl) -> None:
        scope = dict(self.types)
        for param in task.params:
            scope[param.name] = param.type_name
            if param.default is not None:
                self._expression(param.default, scope)
        self._block(task.body, scope)

    def _block(self, statements: tuple[ast.Stmt, ...], scope: dict[str, str]) -> None:
        for statement in statements:
            self._statement(statement, scope)

    def _statement(self, statement: ast.Stmt, scope: dict[str, str]) -> None:
        if isinstance(statement, ast.Let):
            value_type = self._expression(statement.value, scope)
            if _literal_type(value_type) != "any" and not _assignable(
                value_type, statement.type_name
            ):
                raise self._error(statement, "CM-E302", f"type mismatch for {statement.name}")
            scope[statement.name] = statement.type_name
        elif isinstance(statement, ast.Assign):
            if isinstance(statement.target, ast.Name):
                scope.setdefault(statement.target.name, "any")
            else:
                self._expression(statement.target, scope)
            self._expression(statement.value, scope)
        elif isinstance(statement, ast.IfStmt):
            for condition, body in statement.branches:
                self._expression(condition, scope)
                self._block(body, dict(scope))
            self._block(statement.else_block, dict(scope))
        elif isinstance(statement, ast.While):
            self._expression(statement.condition, scope)
            self._block(statement.body, dict(scope))
        elif isinstance(statement, ast.For):
            self._expression(statement.iterable, scope)
            inner = dict(scope)
            inner[statement.name] = "any"
            if statement.second:
                inner[statement.second] = "any"
            self._block(statement.body, inner)
        elif isinstance(statement, ast.Return):
            if statement.value is not None:
                self._expression(statement.value, scope)
        elif isinstance(statement, ast.Try):
            self._block(statement.body, dict(scope))
            inner = dict(scope)
            inner[statement.name] = "any"
            self._block(statement.handler, inner)
        elif isinstance(statement, ast.ExprStmt):
            self._expression(statement.value, scope)

    def _expression(self, expression: ast.Expr, scope: dict[str, str]) -> str:
        if isinstance(expression, ast.Literal):
            return _literal_type(type(expression.value).__name__)
        if isinstance(expression, ast.Name):
            if expression.name not in scope:
                raise self._error(expression, "CM-E301", f"unknown name {expression.name}")
            return scope[expression.name]
        if isinstance(expression, ast.FString):
            for part in expression.parts:
                if isinstance(part, ast.Interpolation):
                    self._expression(part.expression, scope)
            return "str"
        if isinstance(expression, ast.Unary):
            self._expression(expression.operand, scope)
            return "bool" if expression.op == "not" else "any"
        if isinstance(expression, ast.Binary):
            self._expression(expression.left, scope)
            self._expression(expression.right, scope)
            return "bool" if expression.op in {"==", "!=", "<", "<=", ">", ">=", "in"} else "any"
        if isinstance(expression, ast.Call):
            self._call(expression, scope)
            return "any"
        if isinstance(expression, ast.Member):
            return self._expression(expression.object, scope)
        if isinstance(expression, ast.Index):
            self._expression(expression.object, scope)
            self._expression(expression.index, scope)
            return "any"
        if isinstance(expression, ast.ListLit):
            for item in expression.items:
                self._expression(item, scope)
            return "list[any]"
        if isinstance(expression, ast.MapLit):
            for key, value in expression.entries:
                self._expression(key, scope)
                self._expression(value, scope)
            return "map[str,any]"
        if isinstance(expression, ast.RecordLit):
            fields = self.records.get(expression.name)
            if fields is None:
                raise self._error(expression, "CM-E301", f"unknown type {expression.name}")
            declared = dict(fields)
            supplied = dict(expression.fields)
            for name, value in expression.fields:
                self._expression(value, scope)
                if name not in declared:
                    raise self._error(expression, "CM-E303", f"missing field declaration {name}")
            missing = set(declared) - set(supplied)
            if missing:
                raise self._error(expression, "CM-E303", f"missing field {sorted(missing)[0]}")
            return expression.name
        if isinstance(expression, ast.IfExpr):
            self._expression(expression.condition, scope)
            self._block(expression.then_block, dict(scope))
            self._block(expression.else_block, dict(scope))
            return "any"
        return "any"

    def _call(self, call: ast.Call, scope: dict[str, str]) -> None:
        for argument in call.args:
            self._expression(argument.value, scope)
        func = call.func
        if isinstance(func, ast.Member) and isinstance(func.object, ast.Name):
            full = f"{func.object.name}.{func.name}"
            if func.object.name not in _NAMESPACES:
                raise self._error(func, "CM-E301", f"unknown namespace {func.object.name}")
            capability = _CAPS.get(full)
            if capability == "browser" and func.name == "eval_js" and not self.policy.allow_js:
                raise self._error(func, "CM-E406", "browser eval_js requires allow_js")
            if capability is not None and not _has_capability(self.policy, capability):
                raise self._error(func, _CAP_ERRORS[capability], f"{capability} access denied")
            return
        if isinstance(func, ast.Name):
            if func.name in _GLOBALS or func.name in _NAMESPACES:
                return
            task = self.tasks.get(func.name)
            if task is None and func.name not in self.flows:
                raise self._error(func, "CM-E301", f"unknown function {func.name}")
            if task is not None:
                required = sum(param.default is None for param in task.params)
                if len(call.args) < required or len(call.args) > len(task.params):
                    raise self._error(func, "CM-E304", f"wrong argument count for {func.name}")
            return
        self._expression(func, scope)


def _literal_type(name: str) -> str:
    """Map a Python type name to a CM type."""
    return {"int": "int", "float": "float", "str": "str", "bool": "bool", "NoneType": "void"}.get(
        name, "any"
    )


def _assignable(value: str, declared: str) -> bool:
    """Return whether a value type can be assigned to a declared type."""
    if value == declared or declared == "any":
        return True
    return value == "int" and declared == "float"


def _has_capability(policy: CapabilitySet, capability: str) -> bool:
    """Return whether a capability is granted."""
    if capability in {"fs_read", "fs_write", "env_read"}:
        return bool(getattr(policy, capability))
    return policy.requires(capability)


def check(program: ast.Program, policy: CapabilitySet) -> None:
    """Check a parsed program against a capability policy."""
    Checker(program, policy).check()
