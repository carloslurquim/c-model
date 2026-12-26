"""Bounded tree-walking interpreter for CM programs."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from ..errors import CmError, SourceLocation
from . import ast, builtins
from .runtime_values import RecordValue, to_json


class _Return(Exception):
    """Internal return signal."""

    def __init__(self, value: Any) -> None:
        super().__init__()
        self.value = value


class _Break(Exception):
    """Internal break signal."""


class _Continue(Exception):
    """Internal continue signal."""


class Interpreter:
    """Execute a checked CM program with step, wall, and output limits."""

    def __init__(
        self,
        program: ast.Program,
        context: builtins.BuiltinContext,
        *,
        flow_name: str | None = None,
        script_args: dict[str, Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.program = program
        self.context = context
        self.flow_name = flow_name
        self.script_args = script_args or {}
        self.clock = clock
        self.sleep = sleep
        self.scopes: list[dict[str, Any]] = [dict(self.script_args)]
        self.steps = 0
        self.deadline = clock() + context.limits.max_wall_ms / 1000
        self.tasks = {item.name: item for item in program.items if isinstance(item, ast.TaskDecl)}
        self.flows = {item.name: item for item in program.items if isinstance(item, ast.FlowDecl)}
        self.records = {item.name: item for item in program.items if isinstance(item, ast.TypeDecl)}
        self.constants: dict[str, Any] = {}
        self.context.job_handles["callback"] = self.call_task

    def _location(self, node: ast.Node) -> SourceLocation:
        return SourceLocation("<script>", node.line, node.column, node.span)

    def _error(self, node: ast.Node, code: str, message: str) -> CmError:
        return CmError(code, message, location=self._location(node))

    def _tick(self, node: ast.Node) -> None:
        self.steps += 1
        if self.steps > self.context.limits.max_steps:
            raise self._error(node, "CM-E601", "step limit exceeded")
        if self.clock() > self.deadline:
            raise self._error(node, "CM-E602", "wall time limit exceeded")

    def _lookup(self, name: str) -> Any:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        if name in self.constants:
            return self.constants[name]
        raise CmError("CM-E301", f"unknown name {name}")

    def _assign(self, name: str, value: Any) -> None:
        for scope in reversed(self.scopes):
            if name in scope:
                scope[name] = value
                return
        self.scopes[-1][name] = value

    def run(self) -> dict[str, Any]:
        """Run module constants and the selected flow, returning a summary."""
        for item in self.program.items:
            if isinstance(item, ast.ConstDecl):
                self._tick(item)
                self.constants[item.name] = self._eval(item.value)
        results: dict[str, Any] = {}
        if self.flow_name is not None:
            flow = self.flows.get(self.flow_name)
            if flow is None:
                raise CmError("CM-E501", f"unknown flow: {self.flow_name}")
            self._run_flow(flow)
            results[flow.name] = True
            return results
        for item in self.program.items:
            if isinstance(item, ast.FlowDecl):
                self._run_flow(item)
                results[item.name] = True
        return results

    def _run_flow(self, flow: ast.FlowDecl) -> None:
        self.scopes.append({})
        try:
            self._exec_block(flow.body)
        finally:
            self.scopes.pop()

    def call_task(self, name: str, args: list[Any]) -> Any:
        """Call a declared task with positional arguments."""
        task = self.tasks.get(name)
        if task is None:
            raise CmError("CM-E501", f"unknown task: {name}")
        if len(args) > len(task.params):
            raise CmError("CM-E304", f"wrong argument count for {name}")
        scope: dict[str, Any] = {}
        for index, param in enumerate(task.params):
            if index < len(args):
                scope[param.name] = args[index]
            elif param.default is not None:
                scope[param.name] = self._eval(param.default)
            else:
                raise CmError("CM-E304", f"missing argument {param.name}")
        self.scopes.append(scope)
        try:
            try:
                self._exec_block(task.body)
            except _Return as returned:
                return returned.value
            return None
        finally:
            self.scopes.pop()

    def _exec_block(self, statements: tuple[ast.Stmt, ...]) -> None:
        for statement in statements:
            self._exec(statement)

    def _eval_block(self, statements: tuple[ast.Stmt, ...]) -> Any:
        """Execute a block and return its final expression value."""
        result: Any = None
        for statement in statements:
            self._exec(statement)
            if isinstance(statement, ast.ExprStmt):
                result = self._eval(statement.value)
        return result

    def _exec(self, statement: ast.Stmt) -> None:
        self._tick(statement)
        if isinstance(statement, ast.Let):
            self.scopes[-1][statement.name] = self._eval(statement.value)
        elif isinstance(statement, ast.Assign):
            self._assign_target(statement.target, self._eval(statement.value))
        elif isinstance(statement, ast.IfStmt):
            for condition, body in statement.branches:
                if self._truth(condition, self._eval(condition)):
                    self.scopes.append({})
                    try:
                        self._exec_block(body)
                    finally:
                        self.scopes.pop()
                    return
            self.scopes.append({})
            try:
                self._exec_block(statement.else_block)
            finally:
                self.scopes.pop()
        elif isinstance(statement, ast.While):
            while self._truth(statement.condition, self._eval(statement.condition)):
                self._tick(statement)
                self.scopes.append({})
                try:
                    self._exec_block(statement.body)
                except _Break:
                    return
                except _Continue:
                    continue
                finally:
                    self.scopes.pop()
        elif isinstance(statement, ast.For):
            iterable = self._eval(statement.iterable)
            items = list(iterable.items()) if isinstance(iterable, dict) else list(iterable)
            for item in items:
                self._tick(statement)
                scope: dict[str, Any] = {}
                if statement.second and isinstance(item, tuple):
                    scope[statement.name], scope[statement.second] = item
                else:
                    scope[statement.name] = item
                self.scopes.append(scope)
                try:
                    self._exec_block(statement.body)
                except _Break:
                    return
                except _Continue:
                    continue
                finally:
                    self.scopes.pop()
        elif isinstance(statement, ast.Return):
            raise _Return(self._eval(statement.value) if statement.value is not None else None)
        elif isinstance(statement, ast.Break):
            raise _Break()
        elif isinstance(statement, ast.Continue):
            raise _Continue()
        elif isinstance(statement, ast.Try):
            try:
                self._exec_block(statement.body)
            except Exception as exc:
                error = exc if isinstance(exc, CmError) else CmError("CM-E504", str(exc))
                self.scopes.append(
                    {
                        statement.name: {
                            "code": error.code,
                            "message": error.message,
                            "kind": type(error).__name__,
                        }
                    }
                )
                try:
                    self._exec_block(statement.handler)
                finally:
                    self.scopes.pop()
        elif isinstance(statement, ast.ExprStmt):
            self._eval(statement.value)

    def _assign_target(self, target: Any, value: Any) -> None:
        if isinstance(target, ast.Name):
            self._assign(target.name, value)
            return
        if isinstance(target, ast.Member):
            record = self._eval(target.object)
            if isinstance(record, RecordValue):
                record.fields[target.name] = value
                return
            if isinstance(record, dict):
                record[target.name] = value
                return
        if isinstance(target, ast.Index):
            container = self._eval(target.object)
            index = self._eval(target.index)
            if isinstance(container, (list, dict)):
                container[index] = value
                return
        raise self._error(target, "CM-E502", "invalid assignment target")

    def _truth(self, node: ast.Node, value: Any) -> bool:
        if not isinstance(value, bool):
            raise self._error(node, "CM-E302", "condition must be bool")
        return value

    def _eval(self, expression: Any) -> Any:
        self._tick(expression)
        if isinstance(expression, ast.Literal):
            return expression.value
        if isinstance(expression, ast.Name):
            return self._lookup(expression.name)
        if isinstance(expression, ast.FString):
            parts: list[str] = []
            for part in expression.parts:
                if isinstance(part, str):
                    parts.append(part)
                else:
                    value = self._eval(part.expression)
                    parts.append(format(value, part.spec) if part.spec else str(value))
            return "".join(parts)
        if isinstance(expression, ast.Unary):
            value = self._eval(expression.operand)
            if expression.op == "not":
                return not self._truth(expression, value)
            if expression.op == "-" and isinstance(value, (int, float)):
                return -value
            raise self._error(expression, "CM-E302", "invalid unary operand")
        if isinstance(expression, ast.Binary):
            return self._binary(expression)
        if isinstance(expression, ast.Call):
            return self._call(expression)
        if isinstance(expression, ast.Member):
            if isinstance(expression.object, ast.Name) and expression.object.name in {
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
                "str",
                "math",
                "browser",
            }:
                raise self._error(expression, "CM-E301", "namespace requires a call")
            value = self._eval(expression.object)
            if isinstance(value, RecordValue):
                if expression.name not in value.fields:
                    raise self._error(expression, "CM-E303", f"missing field {expression.name}")
                return value.fields[expression.name]
            if isinstance(value, dict):
                return value.get(expression.name)
        if isinstance(expression, ast.Index):
            value = self._eval(expression.object)
            index = self._eval(expression.index)
            if isinstance(value, dict):
                return value.get(index)
            if isinstance(value, (list, str)) and isinstance(index, int):
                if index < 0 or index >= len(value):
                    raise self._error(expression, "CM-E502", "index out of range")
                return value[index]
            raise self._error(expression, "CM-E502", "invalid index")
        if isinstance(expression, ast.ListLit):
            return [self._eval(item) for item in expression.items]
        if isinstance(expression, ast.MapLit):
            return {self._eval(key): self._eval(value) for key, value in expression.entries}
        if isinstance(expression, ast.RecordLit):
            declaration = self.records.get(expression.name)
            if declaration is None:
                raise self._error(expression, "CM-E301", f"unknown type {expression.name}")
            values = {name: self._eval(value) for name, value in expression.fields}
            missing = {name for name, _ in declaration.fields} - set(values)
            if missing:
                raise self._error(expression, "CM-E303", f"missing field {sorted(missing)[0]}")
            return RecordValue(expression.name, values)
        if isinstance(expression, ast.IfExpr):
            for condition, block in [(expression.condition, expression.then_block)]:
                if self._truth(condition, self._eval(condition)):
                    self.scopes.append({})
                    try:
                        result = self._eval_block(block)
                    finally:
                        self.scopes.pop()
                    return result
            self.scopes.append({})
            try:
                result = self._eval_block(expression.else_block)
            finally:
                self.scopes.pop()
            return result
        raise self._error(expression, "CM-E501", "invalid expression")

    def _binary(self, expression: ast.Binary) -> Any:
        left = self._eval(expression.left)
        right = self._eval(expression.right)
        op = expression.op
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            if right == 0:
                raise self._error(expression, "CM-E501", "division by zero")
            return left / right
        if op == "%":
            if right == 0:
                raise self._error(expression, "CM-E501", "division by zero")
            return left % right
        if op == "==":
            return to_json(left) == to_json(right)
        if op == "!=":
            return to_json(left) != to_json(right)
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        if op == ">":
            return left > right
        if op == ">=":
            return left >= right
        if op == "in":
            return left in right
        if op == "and":
            return self._truth(expression, left) and self._truth(expression, right)
        if op == "or":
            return self._truth(expression, left) or self._truth(expression, right)
        raise self._error(expression, "CM-E501", f"unknown operator {op}")

    def _call(self, expression: ast.Call) -> Any:
        args = [self._eval(argument.value) for argument in expression.args]
        func = expression.func
        if isinstance(func, ast.Member) and isinstance(func.object, ast.Name):
            namespace = func.object.name
            if namespace == "jobs":
                return builtins.job_call(func.name, args, self.context)
            if namespace == "str":
                return builtins.string_call(func.name, args)
            if namespace == "math":
                return builtins.math_call(func.name, args)
            if namespace == "browser":
                return builtins.browser_call(func.name, args, self.context)
            return builtins.call(namespace, func.name, args, self.context)
        if isinstance(func, ast.Name):
            if func.name in self.tasks:
                return self.call_task(func.name, args)
            if func.name in self.flows:
                self._run_flow(self.flows[func.name])
                return True
            from .builtins.text_mod import call_global

            return call_global(func.name, args)
        raise self._error(expression, "CM-E501", "invalid call target")


def run_program(
    program: ast.Program,
    context: builtins.BuiltinContext,
    *,
    flow_name: str | None = None,
    script_args: dict[str, Any] | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Execute a program and return its result summary."""
    return Interpreter(
        program,
        context,
        flow_name=flow_name,
        script_args=script_args,
        clock=clock,
        sleep=sleep,
    ).run()
