"""Recursive-descent parser for the CM grammar."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from ..errors import CmError, SourceLocation
from . import ast
from .lexer import tokenize
from .tokens import Token


class Parser:
    """Parser over one CM token stream."""

    def __init__(self, tokens: Sequence[Token], path: str) -> None:
        self.tokens = list(tokens)
        self.path = path
        self.position = 0

    @classmethod
    def from_source(cls, source: str, path: str = "<memory>") -> Parser:
        """Create a parser from source text."""
        return cls(tokenize(source, path), path)

    def _token(self) -> Token:
        return self.tokens[min(self.position, len(self.tokens) - 1)]

    def _at(self, kind: str) -> bool:
        return self._token().kind == kind

    def _next(self) -> Token:
        token = self._token()
        if token.kind != "EOF":
            self.position += 1
        return token

    def _error(self, token: Token, message: str, code: str = "CM-E201") -> CmError:
        return CmError(
            code,
            message,
            location=SourceLocation(self.path, token.line, token.column, token.span),
        )

    def _expect(self, kind: str) -> Token:
        token = self._token()
        if token.kind != kind:
            raise self._error(token, f"expected {kind}, got {token.kind or 'end of file'}")
        return self._next()

    def _skip_newlines(self) -> None:
        while self._at("NEWLINE"):
            self._next()

    def parse_program(self) -> ast.Program:
        """Parse a complete program."""
        pragmas: list[ast.Pragma] = []
        items: list[ast.Item] = []
        while not self._at("EOF"):
            self._skip_newlines()
            if self._at("EOF"):
                break
            if self._at("@"):
                pragmas.append(self._pragma())
                continue
            items.append(self._item())
            self._skip_newlines()
        return ast.Program(1, 1, items=tuple(items), pragmas=tuple(pragmas))

    def _pragma(self) -> ast.Pragma:
        token = self._next()
        name = self._expect("IDENT").value
        args: dict[str, Any] = {}
        if self._at("("):
            self._next()
            while not self._at(")"):
                key = self._expect("IDENT").value
                self._expect("=")
                args[key] = self._pragma_value()
                if self._at(","):
                    self._next()
                    continue
                break
            self._expect(")")
        if self._at("NEWLINE"):
            self._next()
        return ast.Pragma(token.line, token.column, name=name, args=args)

    def _pragma_value(self) -> Any:
        token = self._token()
        if token.kind == "[":
            self._next()
            values: list[Any] = []
            while not self._at("]"):
                values.append(self._pragma_value())
                if self._at(","):
                    self._next()
                    continue
                break
            self._expect("]")
            return values
        if token.kind in {"STRING", "FSTRING"}:
            return self._next().value
        if token.kind == "INT":
            return int(self._next().value)
        if token.kind == "FLOAT":
            return float(self._next().value)
        if token.kind == "LITERAL":
            value = self._next().value
            return {"true": True, "false": False, "none": None}[value]
        raise self._error(token, "invalid pragma value")

    def _item(self) -> ast.Item:
        token = self._token()
        if token.kind == "TYPE":
            return self._type_decl()
        if token.kind == "TASK":
            return self._task_decl()
        if token.kind == "FLOW":
            return self._flow_decl()
        if token.kind == "SCHEDULE":
            return self._schedule_decl()
        if token.kind == "LET":
            return self._const_decl()
        raise self._error(token, "expected declaration")

    def _type_decl(self) -> ast.TypeDecl:
        token = self._expect("TYPE")
        name = self._expect("IDENT").value
        self._expect("=")
        self._expect("{")
        fields: list[tuple[str, str]] = []
        while not self._at("}"):
            field_name = self._expect("IDENT").value
            self._expect(":")
            fields.append((field_name, self._type_name()))
            if self._at(","):
                self._next()
                continue
            break
        self._expect("}")
        self._end_line()
        return ast.TypeDecl(token.line, token.column, name=name, fields=tuple(fields))

    def _type_name(self) -> str:
        token = self._next()
        if token.kind not in {"IDENT", "TYPE"} and token.value not in {
            "int",
            "float",
            "str",
            "bool",
            "void",
            "any",
            "list",
            "map",
            "option",
        }:
            raise self._error(token, "expected type")
        name = token.value
        if name in {"list", "map", "option"} and self._at("["):
            self._next()
            inner = self._type_name()
            if name == "map":
                self._expect(",")
                inner += "," + self._type_name()
            self._expect("]")
            return f"{name}[{inner}]"
        return name

    def _task_decl(self) -> ast.TaskDecl:
        token = self._expect("TASK")
        name = self._expect("IDENT").value
        self._expect("(")
        params: list[ast.Param] = []
        while not self._at(")"):
            param_token = self._token()
            param_name = self._expect("IDENT").value
            self._expect(":")
            type_name = self._type_name()
            default = None
            if self._at("="):
                self._next()
                default = self._expression()
            params.append(
                ast.Param(param_token.line, param_token.column, param_name, type_name, default)
            )
            if self._at(","):
                self._next()
                continue
            break
        self._expect(")")
        return_type = "void"
        if self._at("->"):
            self._next()
            return_type = self._type_name()
        body = self._block()
        return ast.TaskDecl(token.line, token.column, name, tuple(params), return_type, body)

    def _flow_decl(self) -> ast.FlowDecl:
        token = self._expect("FLOW")
        name = self._expect("IDENT").value
        return ast.FlowDecl(token.line, token.column, name, self._block())

    def _schedule_decl(self) -> ast.ScheduleDecl:
        token = self._expect("SCHEDULE")
        name = self._expect("IDENT").value
        self._expect("=")
        kind = self._next()
        if kind.kind not in {"CRON", "EVERY"}:
            raise self._error(kind, "expected cron or every")
        self._expect("(")
        value = self._expect("STRING").value
        self._expect(")")
        self._expect("->")
        call = self._expression()
        if isinstance(call, ast.Name):
            call = ast.Call(call.line, call.column, call)
        if not isinstance(call, ast.Call):
            raise self._error(self._token(), "expected call in schedule")
        self._end_line()
        return ast.ScheduleDecl(
            token.line,
            token.column,
            name,
            ast.Schedule(kind.line, kind.column, kind.kind.lower(), value),
            call,
        )

    def _const_decl(self) -> ast.ConstDecl:
        token = self._expect("LET")
        name = self._expect("IDENT").value
        self._expect(":")
        type_name = self._type_name()
        self._expect("=")
        value = self._expression()
        self._end_line()
        return ast.ConstDecl(token.line, token.column, name, type_name, value)

    def _end_line(self) -> None:
        if self._at("NEWLINE"):
            self._next()
        elif not self._at("EOF") and not self._at("}"):
            raise self._error(self._token(), "expected end of line")

    def _block(self) -> tuple[ast.Stmt, ...]:
        self._expect("{")
        statements: list[ast.Stmt] = []
        self._skip_newlines()
        while not self._at("}"):
            if self._at("EOF"):
                raise self._error(self._token(), "expected block", "CM-E202")
            statements.append(self._statement())
            self._skip_newlines()
        self._expect("}")
        return tuple(statements)

    def _statement(self) -> ast.Stmt:
        token = self._token()
        if token.kind == "LET":
            self._next()
            name = self._expect("IDENT").value
            self._expect(":")
            type_name = self._type_name()
            self._expect("=")
            value = self._expression()
            self._end_line()
            return ast.Let(token.line, token.column, name, type_name, value)
        if token.kind == "IF":
            return self._if_statement()
        if token.kind == "WHILE":
            self._next()
            condition = self._expression()
            return ast.While(token.line, token.column, condition, self._block())
        if token.kind == "FOR":
            self._next()
            name = self._expect("IDENT").value
            second = None
            if self._at(","):
                self._next()
                second = self._expect("IDENT").value
            self._expect("IN")
            iterable = self._expression()
            return ast.For(token.line, token.column, name, second, iterable, self._block())
        if token.kind == "RETURN":
            self._next()
            return_value: ast.Expr | None = (
                None if self._at("NEWLINE") or self._at("}") else self._expression()
            )
            self._end_line()
            return ast.Return(token.line, token.column, return_value)
        if token.kind == "BREAK":
            self._next()
            self._end_line()
            return ast.Break(token.line, token.column)
        if token.kind == "CONTINUE":
            self._next()
            self._end_line()
            return ast.Continue(token.line, token.column)
        if token.kind == "TRY":
            self._next()
            body = self._block()
            self._expect("CATCH")
            name = self._expect("IDENT").value
            return ast.Try(token.line, token.column, body, name, self._block())
        value = self._expression()
        if self._at("="):
            self._next()
            assigned = self._expression()
            self._end_line()
            if not isinstance(value, (ast.Name, ast.Member, ast.Index)):
                raise self._error(token, "invalid assignment target")
            return ast.Assign(token.line, token.column, value, assigned)
        self._end_line()
        return ast.ExprStmt(token.line, token.column, value)

    def _if_statement(self) -> ast.IfStmt:
        token = self._expect("IF")
        branches: list[tuple[ast.Expr, tuple[ast.Stmt, ...]]] = []
        condition = self._expression()
        branches.append((condition, self._block()))
        self._skip_newlines()
        while self._at("ELIF"):
            self._next()
            condition = self._expression()
            branches.append((condition, self._block()))
            self._skip_newlines()
        else_block: tuple[ast.Stmt, ...] = ()
        if self._at("ELSE"):
            self._next()
            else_block = self._block()
        return ast.IfStmt(token.line, token.column, tuple(branches), else_block)

    def _expression(self) -> ast.Expr:
        return self._or()

    def _or(self) -> ast.Expr:
        left = self._and()
        while self._at("OR"):
            token = self._next()
            left = ast.Binary(token.line, token.column, "or", left, self._and())
        return left

    def _and(self) -> ast.Expr:
        left = self._not()
        while self._at("AND"):
            token = self._next()
            left = ast.Binary(token.line, token.column, "and", left, self._not())
        return left

    def _not(self) -> ast.Expr:
        if self._at("NOT"):
            token = self._next()
            return ast.Unary(token.line, token.column, "not", self._not())
        return self._comparison()

    def _comparison(self) -> ast.Expr:
        left = self._add()
        operators = {"==", "!=", "<", "<=", ">", ">=", "IN"}
        if self._token().kind in operators:
            token = self._next()
            return ast.Binary(token.line, token.column, token.kind.lower(), left, self._add())
        return left

    def _add(self) -> ast.Expr:
        left = self._multiply()
        while self._at("+") or self._at("-"):
            token = self._next()
            left = ast.Binary(token.line, token.column, token.kind, left, self._multiply())
        return left

    def _multiply(self) -> ast.Expr:
        left = self._unary()
        while self._at("*") or self._at("/") or self._at("%"):
            token = self._next()
            left = ast.Binary(token.line, token.column, token.kind, left, self._unary())
        return left

    def _unary(self) -> ast.Expr:
        if self._at("-"):
            token = self._next()
            return ast.Unary(token.line, token.column, "-", self._unary())
        return self._postfix()

    def _postfix(self) -> ast.Expr:
        value = self._primary()
        while True:
            token = self._token()
            if token.kind == "(":
                self._next()
                args: list[ast.CallArg] = []
                while not self._at(")"):
                    name = None
                    if (
                        self._at("IDENT")
                        and self.tokens[min(self.position + 1, len(self.tokens) - 1)].kind == "="
                    ):
                        name = self._next().value
                        self._next()
                    args.append(ast.CallArg(token.line, token.column, self._expression(), name))
                    if self._at(","):
                        self._next()
                        continue
                    break
                self._expect(")")
                value = ast.Call(token.line, token.column, value, tuple(args))
            elif token.kind == ".":
                self._next()
                member = self._expect("IDENT")
                value = ast.Member(member.line, member.column, value, member.value)
            elif token.kind == "[":
                self._next()
                index = self._expression()
                self._expect("]")
                value = ast.Index(token.line, token.column, value, index)
            else:
                return value

    def _primary(self) -> ast.Expr:
        token = self._token()
        if token.kind in {"INT", "FLOAT", "STRING", "LITERAL"}:
            self._next()
            if token.kind == "INT":
                value: Any = int(token.value)
            elif token.kind == "FLOAT":
                value = float(token.value)
            elif token.kind == "STRING":
                value = token.value
            else:
                value = {"true": True, "false": False, "none": None}[token.value]
            return ast.Literal(token.line, token.column, value, span=token.span)
        if token.kind == "FSTRING":
            self._next()
            return self._fstring(token)
        if token.kind == "IDENT":
            self._next()
            if self._at("{"):
                self._next()
                fields: list[tuple[str, ast.Expr]] = []
                while not self._at("}"):
                    name = self._expect("IDENT").value
                    self._expect(":")
                    fields.append((name, self._expression()))
                    if self._at(","):
                        self._next()
                        continue
                    break
                self._expect("}")
                return ast.RecordLit(token.line, token.column, token.value, tuple(fields))
            return ast.Name(token.line, token.column, token.value, span=token.span)
        if token.kind == "(":
            self._next()
            value = self._expression()
            self._expect(")")
            return cast(ast.Expr, value)
        if token.kind == "[":
            self._next()
            items: list[ast.Expr] = []
            while not self._at("]"):
                items.append(self._expression())
                if self._at(","):
                    self._next()
                    continue
                break
            self._expect("]")
            return ast.ListLit(token.line, token.column, tuple(items))
        if token.kind == "{":
            self._next()
            entries: list[tuple[ast.Expr, ast.Expr]] = []
            while not self._at("}"):
                key = self._expression()
                self._expect(":")
                entries.append((key, self._expression()))
                if self._at(","):
                    self._next()
                    continue
                break
            self._expect("}")
            return ast.MapLit(token.line, token.column, tuple(entries))
        if token.kind == "IF":
            self._next()
            condition = self._expression()
            then_block = self._block()
            self._expect("ELSE")
            return ast.IfExpr(token.line, token.column, condition, then_block, self._block())
        raise self._error(token, "expected expression")

    def _fstring(self, token: Token) -> ast.FString:
        """Parse an f-string body into text and interpolations."""
        parts: list[str | ast.Interpolation] = []
        text = token.value
        index = 0
        buffer = ""
        while index < len(text):
            if text[index] == "{" and index + 1 < len(text) and text[index + 1] == "{":
                buffer += "{"
                index += 2
                continue
            if text[index] == "}" and index + 1 < len(text) and text[index + 1] == "}":
                buffer += "}"
                index += 2
                continue
            if text[index] != "{":
                buffer += text[index]
                index += 1
                continue
            if buffer:
                parts.append(buffer)
                buffer = ""
            end = text.find("}", index + 1)
            if end < 0:
                raise self._error(token, "unterminated interpolation", "CM-E102")
            inner = text[index + 1 : end]
            spec = ""
            if ":" in inner:
                inner, spec = inner.split(":", 1)
            sub = Parser.from_source(f"({inner.strip()})", self.path)
            expression = sub._expression()
            sub._expect("EOF")
            parts.append(
                ast.Interpolation(token.line, token.column, expression=expression, spec=spec)
            )
            index = end + 1
        if buffer:
            parts.append(buffer)
        return ast.FString(token.line, token.column, tuple(parts))


def parse(source: str, path: str = "<memory>") -> ast.Program:
    """Parse CM source into a program."""
    return Parser.from_source(source, path).parse_program()
