#!/usr/bin/env python3
"""Reference interpreter for the experimental FROST language.

This interpreter is a development aid for validating syntax and semantics. It
is deliberately small; it is not the production compiler or a performance
implementation.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import difflib
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    from .typecheck import StaticTypeError, check as static_check
    from .optimizer import optimize
except ImportError:  # Running this file directly as a script.
    from typecheck import StaticTypeError, check as static_check
    from optimizer import optimize


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int
    start: int
    end: int


TOKEN_RE = re.compile(
    r'(?P<SPACE>[ \t]+)|'
    r'(?P<COMMENT>\#[^\r\n]*)|'
    r'(?P<NUMBER>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|'
    r'(?P<STRING>"(?:\\.|[^"\\])*")|'
    r'(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)|'
    r'(?P<OP>->|==|!=|<=|>=|[+*/=(){}\-,<>:\[\]])|'
    r'(?P<SEMICOLON>;)|'
    r'(?P<NEWLINE>\r\n|\r|\n)|'
    r'(?P<OTHER>.)'
)


@dataclass(frozen=True)
class SourceLocation:
    offset: int
    line: int
    column: int


@dataclass(frozen=True)
class SourceMap:
    """Translate source offsets into stable, one-based line/column locations."""

    source: str
    line_starts: tuple[int, ...]

    @classmethod
    def from_source(cls, source: str) -> "SourceMap":
        starts = [0]
        index = 0
        while index < len(source):
            if source[index] == "\r":
                index += 2 if index + 1 < len(source) and source[index + 1] == "\n" else 1
                starts.append(index)
                continue
            if source[index] == "\n":
                index += 1
                starts.append(index)
                continue
            index += 1
        return cls(source, tuple(starts))

    def location(self, offset: int) -> SourceLocation:
        if not 0 <= offset <= len(self.source):
            raise ValueError("Source offset is outside the source text")
        line_index = bisect.bisect_right(self.line_starts, offset) - 1
        return SourceLocation(
            offset=offset,
            line=line_index + 1,
            column=offset - self.line_starts[line_index] + 1,
        )

    def line_text(self, line: int) -> str:
        if not 1 <= line <= len(self.line_starts):
            raise ValueError("Source line is outside the source text")
        start = self.line_starts[line - 1]
        end = start
        while end < len(self.source) and self.source[end] not in ("\r", "\n"):
            end += 1
        return self.source[start:end]


def format_diagnostic(
    source_map: SourceMap,
    offset: int,
    message: str,
    filename: str = "<source>",
) -> str:
    """Render a compact, source-aware diagnostic with a caret under the location."""
    location = source_map.location(offset)
    line = source_map.line_text(location.line)
    expanded_prefix = line[: location.column - 1].expandtabs(4)
    expanded_line = line.expandtabs(4)
    gutter = str(location.line)
    width = len(gutter)
    return (
        f"{filename}:{location.line}:{location.column}: {message}\n"
        f"{' ' * width} |\n"
        f"{gutter} | {expanded_line}\n"
        f"{' ' * width} | {' ' * len(expanded_prefix)}^"
    )


def parse_source(source: str, filename: str = "<source>"):
    """Lex and parse source, attaching a filename and caret to parser diagnostics."""
    source_map = SourceMap.from_source(source)
    try:
        tokens = lex(source)
        parser = Parser(tokens, source_map)
        statements = parser.parse()
    except FrostError as error:
        message = str(error)
        location = re.search(r" at (\d+):(\d+)$", message)
        if location is not None:
            line, column = (int(value) for value in location.groups())
            if 1 <= line <= len(source_map.line_starts):
                offset = min(
                    source_map.line_starts[line - 1] + column - 1,
                    len(source),
                )
                message = message[:location.start()].rstrip()
                raise FrostError(format_diagnostic(source_map, offset, message, filename)) from error
        if filename != "<source>":
            message = f"{filename}: {message}"
        raise FrostError(message) from error
    return tokens, parser, statements


@dataclass(frozen=True)
class SourceSpan:
    """Half-open source range retained for a parsed syntax node."""

    start: int
    end: int
    line: int
    column: int


class FrostError(Exception):
    """An error in FROST source or its evaluation."""


_MISSING = object()


@dataclass(slots=True)
class Environment:
    values: dict[str, object]
    parent: "Environment | None" = None

    def get(self, name: str):
        # Walk lexical parents iteratively: deeply nested blocks must not consume
        # Python's call stack just to resolve an outer variable.
        environment = self
        while environment is not None:
            value = environment.values.get(name, _MISSING)
            if value is not _MISSING:
                return value
            environment = environment.parent
        raise FrostError(f"Unknown variable {name!r}")

    def declare(self, name: str, value: object) -> None:
        if name in self.values:
            raise FrostError(f"Variable {name!r} is already declared")
        self.values[name] = value

    def contains(self, name: str) -> bool:
        environment = self
        while environment is not None:
            if name in environment.values:
                return True
            environment = environment.parent
        return False

    def assign(self, name: str, value: object) -> None:
        environment = self
        while environment is not None:
            if environment.values.get(name, _MISSING) is not _MISSING:
                environment.values[name] = value
                return
            environment = environment.parent
        raise FrostError(f"Cannot assign to unknown variable {name!r}")


@dataclass(frozen=True)
class Function:
    name: str
    parameters: tuple[str, ...]
    parameter_types: tuple[str | None, ...]
    return_type: str | None
    body: tuple[tuple, ...]


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


def lex(source: str) -> list[Token]:
    tokens: list[Token] = []
    # Building a full source map is only needed for diagnostics. Keep the
    # successful lexer path to a single regex pass over the source.
    source_map = None
    line = column = 1
    for match in TOKEN_RE.finditer(source):
        kind = match.lastgroup
        value = match.group()
        if kind in ("SPACE", "COMMENT"):
            pass
        elif kind == "NEWLINE":
            tokens.append(Token(kind, value, line, column, match.start(), match.end()))
            line += 1
            column = 1
            continue
        elif kind == "OTHER":
            if source_map is None:
                source_map = SourceMap.from_source(source)
            raise FrostError(
                format_diagnostic(source_map, match.start(), f"Unexpected character {value!r}")
            )
        else:
            tokens.append(Token(kind, value, line, column, match.start(), match.end()))
        column += len(value)
    tokens.append(Token("EOF", "", line, column, len(source), len(source)))
    return tokens


class Parser:
    def __init__(self, tokens: list[Token], source_map: SourceMap | None = None):
        self.tokens = tokens
        self.source_map = source_map
        self.node_spans: dict[int, SourceSpan] = {}
        self.index = 0
        self.function_depth = 0
        self.loop_depth = 0
        self.block_depth = 0
        self.nesting_depth = 0
        self.max_nesting_depth = 128

    def current(self) -> Token:
        return self.tokens[self.index]

    def take(self, kind: str | None = None) -> Token:
        token = self.current()
        if kind and token.kind != kind:
            raise FrostError(
                f"Expected {kind}, got {token.value!r} at {token.line}:{token.column}"
            )
        self.index += 1
        return token

    def skip_separators(self) -> None:
        while self.current().kind in ("NEWLINE", "SEMICOLON"):
            self.take()

    def expect(self, kind: str, value: str, message: str) -> None:
        token = self.take(kind)
        if token.value != value:
            raise FrostError(f"{message} at {token.line}:{token.column}")

    def _enter_nesting(self, token: Token) -> None:
        if self.nesting_depth >= self.max_nesting_depth:
            raise FrostError(
                f"Maximum parser nesting depth ({self.max_nesting_depth}) exceeded "
                f"at {token.line}:{token.column}"
            )
        self.nesting_depth += 1

    def parse_type(self) -> str:
        token = self.current()
        self._enter_nesting(token)
        try:
            return self._parse_type()
        finally:
            self.nesting_depth -= 1

    def _parse_type(self) -> str:
        token = self.take("IDENT")
        allowed = {"Int", "Float", "Text", "Bool", "Unit"}
        if token.value == "List":
            opening = self.current()
            if opening.kind != "OP" or opening.value not in ("<", "["):
                raise FrostError("Expected '<' or '[' after List")
            self.take()
            closing = ">" if opening.value == "<" else "]"
            element_type = self.parse_type()
            self.expect("OP", closing, f"Expected '{closing}' after list element type")
            return f"List[{element_type}]"
        if token.value not in allowed:
            raise FrostError(f"Unknown type {token.value!r} at {token.line}:{token.column}")
        return token.value

    def parse(self):
        statements = []
        self.skip_separators()
        while self.current().kind != "EOF":
            statements.append(self.statement())
            if self.current().kind not in ("NEWLINE", "SEMICOLON", "EOF", "}"):
                token = self.current()
                raise FrostError(
                    f"Expected a statement separator at {token.line}:{token.column}"
                )
            self.skip_separators()
        return statements

    def block(self):
        token = self.current()
        self._enter_nesting(token)
        try:
            return self._parse_block()
        finally:
            self.nesting_depth -= 1

    def _parse_block(self):
        self.expect("OP", "{", "Expected '{'")
        self.block_depth += 1
        try:
            self.skip_separators()
            statements = []
            while self.current().kind != "EOF" and not (
                self.current().kind == "OP" and self.current().value == "}"
            ):
                statements.append(self.statement())
                if self.current().kind not in ("NEWLINE", "SEMICOLON") and not (
                    self.current().kind == "OP" and self.current().value == "}"
                ):
                    token = self.current()
                    raise FrostError(
                        f"Expected a statement separator at {token.line}:{token.column}"
                    )
                self.skip_separators()
            self.expect("OP", "}", "Expected '}' to close block")
            return tuple(statements)
        finally:
            self.block_depth -= 1

    def statement(self):
        start = self.current()
        node = self._statement()
        if self.source_map is not None:
            end = self.tokens[self.index - 1]
            self.node_spans[id(node)] = SourceSpan(
                start.start, end.end, start.line, start.column
            )
        return node

    def _statement(self):
        token = self.current()
        if token.kind == "IDENT" and token.value == "import":
            if self.block_depth:
                raise FrostError(
                    f"Imports are only allowed at the top level at {token.line}:{token.column}"
                )
            self.take()
            path_token = self.take("STRING")
            try:
                import ast
                module_path = ast.literal_eval(path_token.value)
            except (SyntaxError, ValueError) as error:
                raise FrostError(f"Invalid import path at {path_token.line}:{path_token.column}") from error
            if not isinstance(module_path, str) or not module_path or "\0" in module_path:
                raise FrostError(f"Import path must be non-empty text at {path_token.line}:{path_token.column}")
            return ("import", module_path)
        if token.kind == "IDENT" and token.value == "let":
            self.take()
            name = self.take("IDENT").value
            annotation = None
            if self.current().kind == "OP" and self.current().value == ":":
                self.take()
                annotation = self.parse_type()
            self.expect("OP", "=", "Expected '=' after variable name")
            return ("let", name, self.expression(), annotation)
        if token.kind == "IDENT" and token.value == "set":
            self.take()
            name = self.take("IDENT").value
            self.expect("OP", "=", "Expected '=' after variable name")
            return ("set", name, self.expression())
        # Python-friendly assignment: first assignment declares; later ones update.
        if token.kind == "IDENT" and self.index + 1 < len(self.tokens):
            following = self.tokens[self.index + 1]
            if following.kind == "OP" and following.value in (":", "="):
                name = self.take("IDENT").value
                annotation = None
                if self.current().kind == "OP" and self.current().value == ":":
                    self.take()
                    annotation = self.parse_type()
                self.expect("OP", "=", "Expected '=' after variable name")
                expression = self.expression()
                return ("assign", name, expression, annotation)
        if token.kind == "IDENT" and token.value == "while":
            self.take()
            condition = self.expression()
            self.loop_depth += 1
            try:
                body = self.block()
            finally:
                self.loop_depth -= 1
            return ("while", condition, body)
        if token.kind == "IDENT" and token.value == "for":
            self.take()
            name = self.take("IDENT").value
            self.expect("IDENT", "in", "Expected 'in' after loop variable")
            iterable = self.expression()
            self.loop_depth += 1
            try:
                body = self.block()
            finally:
                self.loop_depth -= 1
            return ("for", name, iterable, body)
        if token.kind == "IDENT" and token.value in ("break", "continue"):
            if self.loop_depth == 0:
                raise FrostError(f"'{token.value}' can only be used inside a while loop")
            self.take()
            return (token.value,)
        if token.kind == "IDENT" and token.value == "print":
            self.take()
            self.expect("OP", "(", "Expected '(' after print")
            values = []
            if self.current().kind == "OP" and self.current().value == ")":
                self.take()
            else:
                while True:
                    values.append(self.expression())
                    if self.current().kind == "OP" and self.current().value == ",":
                        self.take()
                        if self.current().kind == "OP" and self.current().value == ")":
                            self.take()
                            break
                    else:
                        self.expect("OP", ")", "Expected closing parenthesis after print values")
                        break
            return ("print", values[0] if len(values) == 1 else tuple(values))
        if token.kind == "IDENT" and token.value in ("if", "elif"):
            self.take()
            condition = self.expression()
            then_body = self.block()
            lookahead = self.index
            while lookahead < len(self.tokens) and self.tokens[lookahead].kind == "NEWLINE":
                lookahead += 1
            else_body = ()
            if lookahead < len(self.tokens) and self.tokens[lookahead].kind == "IDENT" and self.tokens[lookahead].value == "elif":
                self.index = lookahead
                else_body = (self.statement(),)
            elif lookahead < len(self.tokens) and self.tokens[lookahead].kind == "IDENT" and self.tokens[lookahead].value == "else":
                self.index = lookahead + 1
                if self.current().kind == "IDENT" and self.current().value in ("if", "elif"):
                    else_body = (self.statement(),)
                else:
                    else_body = self.block()
            return ("if", condition, then_body, else_body)
        if token.kind == "IDENT" and token.value == "return":
            if self.function_depth == 0:
                raise FrostError("'return' can only be used inside a function")
            self.take()
            if self.current().kind in ("NEWLINE", "SEMICOLON", "EOF") or (
                self.current().kind == "OP" and self.current().value == "}"
            ):
                return ("return", ("literal", None))
            return ("return", self.expression())
        if token.kind == "IDENT" and token.value in ("fn", "def"):
            self.take()
            name = self.take("IDENT").value
            self.expect("OP", "(", "Expected '(' after function name")
            parameters = []
            parameter_types = []
            if not (self.current().kind == "OP" and self.current().value == ")"):
                while True:
                    parameters.append(self.take("IDENT").value)
                    parameter_type = None
                    if self.current().kind == "OP" and self.current().value == ":":
                        self.take()
                        parameter_type = self.parse_type()
                    parameter_types.append(parameter_type)
                    if self.current().kind == "OP" and self.current().value == ",":
                        self.take()
                        continue
                    break
            self.expect("OP", ")", "Expected ')' after parameters")
            if len(parameters) != len(set(parameters)):
                raise FrostError(f"Function {name!r} has duplicate parameter names")
            return_type = None
            if self.current().kind == "OP" and self.current().value == "->":
                self.take()
                return_type = self.parse_type()
            self.function_depth += 1
            saved_loop_depth = self.loop_depth
            self.loop_depth = 0
            try:
                body = self.block()
            finally:
                self.function_depth -= 1
                self.loop_depth = saved_loop_depth
            return ("function", Function(name, tuple(parameters), tuple(parameter_types), return_type, body))
        if token.kind == "IDENT" and self.index + 1 < len(self.tokens):
            following = self.tokens[self.index + 1]
            if following.kind == "OP" and following.value == "(":
                return ("expression", self.expression())
        raise FrostError(f"Unknown statement {token.value!r} at {token.line}:{token.column}")

    def expression(self, minimum_precedence: int = 0):
        token = self.current()
        self._enter_nesting(token)
        try:
            return self._expression_with_spans(minimum_precedence)
        finally:
            self.nesting_depth -= 1

    def _expression_with_spans(self, minimum_precedence: int = 0):
        start = self.current()
        node = self._expression(minimum_precedence)
        if self.source_map is not None:
            end = self.tokens[self.index - 1]
            self.node_spans[id(node)] = SourceSpan(
                start.start, end.end, start.line, start.column
            )
        return node

    def _expression(self, minimum_precedence: int = 0):
        token = self.take()
        if token.kind == "NUMBER":
            if "." in token.value or "e" in token.value.lower():
                number = float(token.value)
                if not math.isfinite(number):
                    raise FrostError(
                        f"Float literal must be finite at {token.line}:{token.column}"
                    )
                left = ("literal", number)
            else:
                left = ("literal", int(token.value))
        elif token.kind == "STRING":
            try:
                left = ("literal", ast.literal_eval(token.value))
            except (SyntaxError, ValueError) as error:
                raise FrostError(f"Invalid text literal at {token.line}:{token.column}") from error
        elif token.kind == "IDENT" and token.value in ("true", "false"):
            left = ("literal", token.value == "true")
        elif token.kind == "IDENT" and token.value == "not":
            left = ("unary", "not", self.expression(6))
        elif token.kind == "IDENT":
            left = ("variable", token.value)
        elif token.kind == "OP" and token.value == "[":
            elements = []
            if not (self.current().kind == "OP" and self.current().value == "]"):
                while True:
                    elements.append(self.expression())
                    if self.current().kind == "OP" and self.current().value == ",":
                        self.take()
                        continue
                    break
            self.expect("OP", "]", "Expected ']' after list elements")
            left = ("list", tuple(elements))
        elif token.kind == "OP" and token.value in ("+", "-"):
            left = ("unary", token.value, self.expression(6))
        elif token.kind == "OP" and token.value == "(":
            left = self.expression()
            self.expect("OP", ")", "Expected ')'")
        else:
            raise FrostError(f"Expected an expression at {token.line}:{token.column}")

        while self.current().kind == "OP" and self.current().value in ("(", "["):
            if self.current().value == "(":
                self.take()
                arguments = []
                if not (self.current().kind == "OP" and self.current().value == ")"):
                    while True:
                        arguments.append(self.expression())
                        if self.current().kind == "OP" and self.current().value == ",":
                            self.take()
                            continue
                        break
                self.expect("OP", ")", "Expected ')' after arguments")
                left = ("call", left, tuple(arguments))
            else:
                self.take()
                index = self.expression()
                self.expect("OP", "]", "Expected ']' after index")
                left = ("index", left, index)

        precedence = {
            "or": 1, "and": 2,
            "==": 3, "!=": 3, "<": 3, "<=": 3, ">": 3, ">=": 3,
            "+": 4, "-": 4, "*": 5, "/": 5,
        }
        while True:
            current = self.current()
            operator = current.value if current.kind == "OP" else (
                current.value if current.kind == "IDENT" and current.value in ("and", "or") else None
            )
            if operator not in precedence:
                break
            level = precedence[operator]
            if level < minimum_precedence:
                break
            self.take()
            right = self.expression(level + 1)
            left = ("binary", operator, left, right)
        return left


INT_MIN = -(2 ** 63)
INT_MAX = (2 ** 63) - 1


def checked_integer(value):
    if type(value) is int and not INT_MIN <= value <= INT_MAX:
        raise FrostError("Int overflow: result is outside the signed 64-bit range")
    return value


def evaluate(expression, environment, functions, output, depth=0):
    if depth > 200:
        raise FrostError("Maximum function call depth exceeded")
    kind = expression[0]
    if kind == "literal":
        return expression[1]
    if kind == "list":
        return [evaluate(item, environment, functions, output, depth) for item in expression[1]]
    if kind == "index":
        target = evaluate(expression[1], environment, functions, output, depth)
        index = evaluate(expression[2], environment, functions, output, depth)
        if isinstance(index, bool) or not isinstance(index, int):
            raise FrostError("A list or text index must be an Int")
        if index < 0:
            raise FrostError("Negative indices are not supported")
        try:
            return target[index]
        except (IndexError, TypeError) as error:
            raise FrostError("Index is out of range or the value is not indexable") from error
    if kind == "variable":
        return environment.get(expression[1])
    if kind == "unary":
        _, operator, operand_expr = expression
        operand = evaluate(operand_expr, environment, functions, output, depth)
        if operator == "not":
            if not isinstance(operand, bool):
                raise FrostError("Unary 'not' requires a boolean")
            return not operand
        if isinstance(operand, bool) or not isinstance(operand, (int, float)):
            raise FrostError(f"Unary '{operator}' requires a number")
        return checked_integer(operand if operator == "+" else -operand)
    if kind == "call":
        _, callee, argument_exprs = expression
        if callee[0] != "variable":
            raise FrostError("Only named functions can be called in this prototype")
        name = callee[1]
        if name in ("to_int", "to_float", "to_text"):
            if len(argument_exprs) != 1:
                raise FrostError(f"Function '{name}' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if name == "to_text":
                return format_value(value)
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                raise FrostError(f"Function '{name}' expects a number or Text value")
            try:
                if name == "to_int":
                    if isinstance(value, str):
                        converted = int(value.strip(), 10)
                    else:
                        converted = int(value)
                    return checked_integer(converted)
                converted = float(value)
            except (ValueError, OverflowError) as error:
                raise FrostError(f"Function '{name}' received invalid numeric text or an out-of-range value") from error
            if not math.isfinite(converted):
                raise FrostError(f"Function '{name}' result must be finite")
            return converted
        if name in ("floor", "ceil", "round"):
            if len(argument_exprs) != 1:
                raise FrostError(f"Function '{name}' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise FrostError(f"Function '{name}' expects a number")
            if name == "round" and isinstance(value, int):
                return value
            try:
                if name == "floor":
                    result = math.floor(value)
                elif name == "ceil":
                    result = math.ceil(value)
                else:
                    result = math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)
                return checked_integer(result)
            except (OverflowError, ValueError) as error:
                raise FrostError(f"Function '{name}' requires a finite number within the Int range") from error
        if name == "sign":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'sign' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise FrostError("Function 'sign' expects a number")
            if isinstance(value, float) and math.isnan(value):
                raise FrostError("Function 'sign' does not accept NaN")
            return (value > 0) - (value < 0)
        if name == "sqrt":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'sqrt' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise FrostError("Function 'sqrt' expects a number")
            if value < 0:
                raise FrostError("Function 'sqrt' requires a non-negative number")
            return math.sqrt(value)
        if name == "abs":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'abs' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise FrostError("Function 'abs' expects a number")
            return checked_integer(abs(value))
        if name in ("min", "max"):
            if len(argument_exprs) < 2:
                raise FrostError(f"Function '{name}' expects at least 2 arguments")
            values = [
                evaluate(argument, environment, functions, output, depth)
                for argument in argument_exprs
            ]
            if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
                raise FrostError(f"Function '{name}' expects numeric arguments")
            return min(values) if name == "min" else max(values)
        if name == "lerp":
            if len(argument_exprs) != 3:
                raise FrostError("Function 'lerp' expects 3 arguments")
            values = [evaluate(argument, environment, functions, output, depth) for argument in argument_exprs]
            if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
                raise FrostError("Function 'lerp' expects numeric arguments")
            start, end, amount = values
            return float(start + (end - start) * amount)
        if name == "clamp":
            if len(argument_exprs) != 3:
                raise FrostError("Function 'clamp' expects 3 arguments")
            values = [evaluate(argument, environment, functions, output, depth) for argument in argument_exprs]
            if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
                raise FrostError("Function 'clamp' expects numeric arguments")
            value, lower, upper = values
            if lower > upper:
                raise FrostError("Function 'clamp' lower bound cannot exceed upper bound")
            return max(lower, min(value, upper))
        if name == "index_of":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'index_of' expects 2 arguments")
            target = evaluate(argument_exprs[0], environment, functions, output, depth)
            value = evaluate(argument_exprs[1], environment, functions, output, depth)
            if isinstance(target, str) and isinstance(value, str):
                return target.find(value)
            if isinstance(target, list):
                try:
                    return target.index(value)
                except ValueError:
                    return -1
            raise FrostError("Function 'index_of' expects Text/Text or List/element arguments")
        if name in ("any", "all"):
            if len(argument_exprs) != 1:
                raise FrostError(f"Function '{name}' expects 1 argument")
            values = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(values, list) or any(not isinstance(value, bool) for value in values):
                raise FrostError(f"Function '{name}' expects List[Bool]")
            return any(values) if name == "any" else all(values)
        if name == "extend":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'extend' expects 2 arguments")
            target, values = [evaluate(arg, environment, functions, output, depth) for arg in argument_exprs]
            if not isinstance(target, list) or not isinstance(values, list):
                raise FrostError("Function 'extend' expects two lists")
            if len(target) + len(values) > MAX_LOOP_ITERATIONS:
                raise FrostError("List exceeds maximum collection size")
            target.extend(values)
            return None
        if name == "sorted":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'sorted' expects 1 argument")
            values = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(values, list):
                raise FrostError("Function 'sorted' expects a list")
            if any(type(value) not in (int, float, str) for value in values):
                raise FrostError("Function 'sorted' supports lists of numbers or text")
            if values and any(type(value) is not type(values[0]) for value in values):
                raise FrostError("Function 'sorted' requires a list with one element type")
            return sorted(values)
        if name == "unique":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'unique' expects 1 argument")
            values = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(values, list):
                raise FrostError("Function 'unique' expects a list")
            result = []
            for value in values:
                if value not in result:
                    result.append(value)
            return result
        if name in ("first", "last"):
            if len(argument_exprs) != 1:
                raise FrostError(f"Function '{name}' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(value, (list, str)):
                raise FrostError(f"Function '{name}' expects text or a list")
            if not value:
                raise FrostError(f"Function '{name}' cannot read an empty value")
            return value[0] if name == "first" else value[-1]
        if name in ("take", "drop"):
            if len(argument_exprs) != 2:
                raise FrostError(f"Function '{name}' expects 2 arguments")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            amount = evaluate(argument_exprs[1], environment, functions, output, depth)
            if not isinstance(value, (list, str)):
                raise FrostError(f"Function '{name}' expects text or a list")
            if isinstance(amount, bool) or not isinstance(amount, int):
                raise FrostError(f"Function '{name}' count must be an Int")
            if amount < 0:
                raise FrostError(f"Function '{name}' count cannot be negative")
            return value[:amount] if name == "take" else value[amount:]
        if name == "slice":
            if len(argument_exprs) != 3:
                raise FrostError("Function 'slice' expects 3 arguments")
            value, start, end = [
                evaluate(arg, environment, functions, output, depth)
                for arg in argument_exprs
            ]
            if not isinstance(value, (str, list)):
                raise FrostError("Function 'slice' expects text or a list")
            if isinstance(start, bool) or not isinstance(start, int):
                raise FrostError("Function 'slice' start must be an Int")
            if isinstance(end, bool) or not isinstance(end, int):
                raise FrostError("Function 'slice' end must be an Int")
            if start < 0 or end < 0:
                raise FrostError("Function 'slice' indexes cannot be negative")
            if end < start:
                raise FrostError("Function 'slice' end cannot be less than start")
            return value[start:end]
        if name == "reverse":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'reverse' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if isinstance(value, str):
                return value[::-1]
            if isinstance(value, list):
                return list(reversed(value))
            raise FrostError("Function 'reverse' expects text or a list")
        if name == "count":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'count' expects 2 arguments")
            target = evaluate(argument_exprs[0], environment, functions, output, depth)
            value = evaluate(argument_exprs[1], environment, functions, output, depth)
            if isinstance(target, str) and isinstance(value, str):
                if value == "":
                    raise FrostError("Function 'count' cannot search for empty text")
                return target.count(value)
            if isinstance(target, list):
                return sum(1 for item in target if item == value)
            raise FrostError("Function 'count' expects Text/Text or List/element arguments")
        if name == "assert":
            if len(argument_exprs) not in (1, 2):
                raise FrostError("Function 'assert' expects 1 or 2 arguments")
            condition = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(condition, bool):
                raise FrostError("Function 'assert' condition must be Bool")
            if not condition:
                message = "Assertion failed"
                if len(argument_exprs) == 2:
                    detail = evaluate(argument_exprs[1], environment, functions, output, depth)
                    if not isinstance(detail, str):
                        raise FrostError("Function 'assert' message must be Text")
                    message = "Assertion failed: " + detail
                raise FrostError(message)
            return None
        if name == "is_empty":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'is_empty' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(value, (str, list)):
                raise FrostError("Function 'is_empty' expects text or a list")
            return len(value) == 0
        if name == "clear":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'clear' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(value, list):
                raise FrostError("Function 'clear' expects a list")
            value.clear()
            return None
        if name == "concat":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'concat' expects 2 arguments")
            left, right = [evaluate(arg, environment, functions, output, depth) for arg in argument_exprs]
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if isinstance(left, list) and isinstance(right, list):
                if len(left) + len(right) > MAX_LOOP_ITERATIONS:
                    raise FrostError("List exceeds maximum collection size")
                return left + right
            raise FrostError("Function 'concat' expects two Text values or two lists")
        if name == "repeat_value":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'repeat_value' expects 2 arguments")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            count = evaluate(argument_exprs[1], environment, functions, output, depth)
            if not isinstance(value, (str, list)):
                raise FrostError("Function 'repeat' expects text or a list")
            if isinstance(count, bool) or not isinstance(count, int):
                raise FrostError("Function 'repeat' count must be an Int")
            if count < 0:
                raise FrostError("Function 'repeat' count cannot be negative")
            if len(value) * count > MAX_LOOP_ITERATIONS:
                raise FrostError("Repeated value exceeds maximum collection size")
            return value * count
        if name == "copy":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'copy' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if isinstance(value, list):
                return value.copy()
            if isinstance(value, str):
                return value
            raise FrostError("Function 'copy' expects text or a list")
        if name == "len":
            if len(argument_exprs) != 1:
                raise FrostError("Function 'len' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(value, (str, list)):
                raise FrostError("Function 'len' expects text or a list")
            return len(value)
        if name in ("sum", "average"):
            if len(argument_exprs) != 1:
                raise FrostError(f"Function '{name}' expects 1 argument")
            values = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(values, list) or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
                raise FrostError(f"Function '{name}' expects a numeric list")
            if name == "sum":
                return checked_integer(sum(values))
            if not values:
                raise FrostError("Function 'average' cannot average an empty list")
            return sum(values) / len(values)
        if name in ("upper", "lower", "trim"):
            if len(argument_exprs) != 1:
                raise FrostError(f"Function '{name}' expects 1 argument")
            value = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(value, str):
                raise FrostError(f"Function '{name}' expects a Text argument")
            if name == "upper":
                return value.upper()
            if name == "lower":
                return value.lower()
            return value.strip()
        if name == "split":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'split' expects 2 arguments")
            text, separator = [evaluate(argument, environment, functions, output, depth) for argument in argument_exprs]
            if not isinstance(text, str) or not isinstance(separator, str):
                raise FrostError("Function 'split' expects Text arguments")
            if separator == "":
                raise FrostError("Function 'split' separator cannot be empty")
            return text.split(separator)
        if name == "join":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'join' expects 2 arguments")
            values = evaluate(argument_exprs[0], environment, functions, output, depth)
            separator = evaluate(argument_exprs[1], environment, functions, output, depth)
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values) or not isinstance(separator, str):
                raise FrostError("Function 'join' expects List[Text] and Text arguments")
            return separator.join(values)
        if name in ("starts_with", "ends_with", "replace"):
            expected = 3 if name == "replace" else 2
            if len(argument_exprs) != expected:
                raise FrostError(f"Function '{name}' expects {expected} arguments")
            values = [evaluate(argument, environment, functions, output, depth) for argument in argument_exprs]
            if any(not isinstance(value, str) for value in values):
                raise FrostError(f"Function '{name}' expects Text arguments")
            if name == "starts_with":
                return values[0].startswith(values[1])
            if name == "ends_with":
                return values[0].endswith(values[1])
            return values[0].replace(values[1], values[2])
        if name == "contains":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'contains' expects 2 arguments")
            target = evaluate(argument_exprs[0], environment, functions, output, depth)
            value = evaluate(argument_exprs[1], environment, functions, output, depth)
            if isinstance(target, str) and isinstance(value, str):
                return value in target
            if isinstance(target, list):
                return value in target
            raise FrostError("Function 'contains' expects Text/Text or List/element arguments")
        if name == "range":
            if len(argument_exprs) not in (1, 2, 3):
                raise FrostError("Function 'range' expects 1, 2, or 3 arguments")
            values = [evaluate(argument, environment, functions, output, depth) for argument in argument_exprs]
            if any(isinstance(value, bool) or not isinstance(value, int) for value in values):
                raise FrostError("Function 'range' expects Int arguments")
            if len(values) == 3 and values[2] == 0:
                raise FrostError("Function 'range' step cannot be zero")
            try:
                result = range(*values)
                if len(result) > MAX_LOOP_ITERATIONS:
                    raise FrostError("Range exceeds maximum collection size")
                return list(result)
            except OverflowError as error:
                raise FrostError("Range exceeds maximum collection size") from error
        if name == "insert":
            if len(argument_exprs) != 3:
                raise FrostError("Function 'insert' expects 3 arguments")
            target, index, value = [evaluate(arg, environment, functions, output, depth) for arg in argument_exprs]
            if not isinstance(target, list):
                raise FrostError("Function 'insert' expects a list as its first argument")
            if isinstance(index, bool) or not isinstance(index, int):
                raise FrostError("Function 'insert' index must be an Int")
            if index < 0 or index > len(target):
                raise FrostError("Function 'insert' index is out of range")
            if len(target) >= MAX_LOOP_ITERATIONS:
                raise FrostError("List exceeds maximum collection size")
            target.insert(index, value)
            return None
        if name in ("pop", "remove_at"):
            expected = 1 if name == "pop" else 2
            if len(argument_exprs) != expected:
                raise FrostError(f"Function '{name}' expects {expected} argument(s)")
            target = evaluate(argument_exprs[0], environment, functions, output, depth)
            if not isinstance(target, list):
                raise FrostError(f"Function '{name}' expects a list")
            index = len(target) - 1 if name == "pop" else evaluate(argument_exprs[1], environment, functions, output, depth)
            if isinstance(index, bool) or not isinstance(index, int):
                raise FrostError(f"Function '{name}' index must be an Int")
            if index < 0 or index >= len(target):
                raise FrostError(f"Function '{name}' index is out of range")
            return target.pop(index)
        if name == "push":
            if len(argument_exprs) != 2:
                raise FrostError("Function 'push' expects 2 arguments")
            target = evaluate(argument_exprs[0], environment, functions, output, depth)
            value = evaluate(argument_exprs[1], environment, functions, output, depth)
            if not isinstance(target, list):
                raise FrostError("Function 'push' expects a list as its first argument")
            if len(target) >= MAX_LOOP_ITERATIONS:
                raise FrostError("List exceeds maximum collection size")
            target.append(value)
            return None
        if name not in functions:
            raise FrostError(f"Unknown function {name!r}")
        function = functions[name]
        if len(argument_exprs) != len(function.parameters):
            raise FrostError(
                f"Function {name!r} expects {len(function.parameters)} arguments, "
                f"got {len(argument_exprs)}"
            )
        arguments = [
            evaluate(argument, environment, functions, output, depth)
            for argument in argument_exprs
        ]
        local = Environment(dict(zip(function.parameters, arguments)), environment)
        try:
            execute(function.body, local, functions, output, depth + 1)
        except ReturnSignal as signal:
            return signal.value
        return None

    _, operator, left_expr, right_expr = expression
    left = evaluate(left_expr, environment, functions, output, depth)
    if operator in ("and", "or"):
        if not isinstance(left, bool):
            raise FrostError(f"Operator '{operator}' requires booleans")
        if operator == "and" and not left:
            return False
        if operator == "or" and left:
            return True
        right = evaluate(right_expr, environment, functions, output, depth)
        if not isinstance(right, bool):
            raise FrostError(f"Operator '{operator}' requires booleans")
        return right
    right = evaluate(right_expr, environment, functions, output, depth)
    if operator in ("==", "!="):
        numeric = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (left, right))
        result = left == right if numeric else (type(left) is type(right) and left == right)
        return result if operator == "==" else not result
    if operator in ("<", "<=", ">", ">="):
        numeric = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (left, right))
        textual = all(isinstance(value, str) for value in (left, right))
        if not (numeric or textual):
            raise FrostError(f"Operator '{operator}' requires two numbers or two text values")
        if operator == "<": return left < right
        if operator == "<=": return left <= right
        if operator == ">": return left > right
        return left >= right
    try:
        if operator == "+":
            if isinstance(left, bool) or isinstance(right, bool):
                raise TypeError("booleans are not numbers")
            return checked_integer(left + right)
        if operator == "-":
            if isinstance(left, bool) or isinstance(right, bool):
                raise TypeError("booleans are not numbers")
            return checked_integer(left - right)
        if operator == "*":
            if isinstance(left, bool) or isinstance(right, bool):
                raise TypeError("booleans are not numbers")
            return checked_integer(left * right)
        if operator == "/":
            if isinstance(left, bool) or isinstance(right, bool):
                raise TypeError("booleans are not numbers")
            return left / right
    except (TypeError, ZeroDivisionError) as error:
        raise FrostError(f"Invalid operation: {error}") from error
    raise FrostError(f"Unsupported operator {operator!r}")


MAX_LOOP_ITERATIONS = 100_000


def format_value(value):
    """Format FROST values consistently without leaking Python list syntax."""
    if isinstance(value, list):
        return "[" + ", ".join(format_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return str(value)
    if value is None:
        return "unit"
    return str(value)


def runtime_type_name(value):
    if value is None: return "Unit"
    if isinstance(value, bool): return "Bool"
    if isinstance(value, int): return "Int"
    if isinstance(value, float): return "Float"
    if isinstance(value, str): return "Text"
    if isinstance(value, list):
        if not value: return "List[Unknown]"
        return f"List[{runtime_type_name(value[0])}]"
    return "Unknown"


def runtime_type_compatible(expected, actual):
    if expected == actual or actual == "Unknown":
        return True
    if expected == "Float" and actual == "Int":
        return True
    if expected.startswith("List[") and actual.startswith("List["):
        return runtime_type_compatible(expected[5:-1], actual[5:-1])
    return False


def execute(statements, environment, functions, output, depth=0):
    for statement in statements:
        if statement[0] == "let":
            _, name, expression, _annotation = statement
            environment.declare(name, evaluate(expression, environment, functions, output, depth))
        elif statement[0] == "set":
            _, name, expression = statement
            environment.assign(name, evaluate(expression, environment, functions, output, depth))
        elif statement[0] == "assign":
            _, name, expression, _annotation = statement
            value = evaluate(expression, environment, functions, output, depth)
            if _annotation is not None:
                actual = runtime_type_name(value)
                if not runtime_type_compatible(_annotation, actual):
                    raise FrostError(f"Variable {name!r} is declared {_annotation} but initialized with {actual}")
            if environment.contains(name):
                environment.assign(name, value)
            else:
                environment.declare(name, value)
        elif statement[0] == "print":
            raw_values = statement[1]
            expressions = (raw_values,) if isinstance(raw_values, tuple) and raw_values and isinstance(raw_values[0], str) else raw_values
            values = [format_value(evaluate(expression, environment, functions, output, depth)) for expression in expressions]
            output.append(" ".join(values))
        elif statement[0] == "return":
            raise ReturnSignal(evaluate(statement[1], environment, functions, output, depth))
        elif statement[0] == "break":
            raise BreakSignal()
        elif statement[0] == "continue":
            raise ContinueSignal()
        elif statement[0] == "expression":
            evaluate(statement[1], environment, functions, output, depth)
        elif statement[0] == "if":
            _, condition_expr, then_body, else_body = statement
            condition = evaluate(condition_expr, environment, functions, output, depth)
            if not isinstance(condition, bool):
                raise FrostError("An if condition must be a boolean")
            branch_environment = Environment({}, environment)
            execute(then_body if condition else else_body, branch_environment, functions, output, depth)
        elif statement[0] == "while":
            _, condition_expr, body = statement
            iterations = 0
            while True:
                condition = evaluate(condition_expr, environment, functions, output, depth)
                if not isinstance(condition, bool):
                    raise FrostError("A while condition must be a boolean")
                if not condition:
                    break
                iterations += 1
                if iterations > MAX_LOOP_ITERATIONS:
                    raise FrostError("Maximum loop iteration count exceeded")
                loop_environment = Environment({}, environment)
                try:
                    execute(body, loop_environment, functions, output, depth)
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
        elif statement[0] == "for":
            _, name, iterable_expr, body = statement
            iterable = evaluate(iterable_expr, environment, functions, output, depth)
            if isinstance(iterable, str):
                values = list(iterable)
            elif isinstance(iterable, list):
                values = list(iterable)
            else:
                raise FrostError("A for loop requires a list or text value")
            if len(values) > MAX_LOOP_ITERATIONS:
                raise FrostError("For loop exceeds maximum iteration count")
            for value in values:
                loop_environment = Environment({name: value}, environment)
                try:
                    execute(body, loop_environment, functions, output, depth)
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
        elif statement[0] == "function":
            continue


__version__ = "0.8.0-dev"


def suggest_name(message: str, tokens: list[Token]) -> str:
    """Add a restrained spelling hint when an unknown name closely matches a used name."""
    match = re.search(r"Unknown (variable|function) '([^']+)'", message)
    if match is None:
        return message
    kind, unknown = match.groups()
    reserved = {
        "let", "set", "if", "elif", "else", "while", "for", "in", "break",
        "continue", "return", "fn", "def", "true", "false", "and", "or", "not",
        "print", "assert", "range", "len", "concat", "repeat_value", "is_empty", "clear",
        "push", "insert", "pop", "remove_at", "extend", "copy", "contains", "index_of",
        "any", "all", "sorted", "unique", "first", "last", "take", "drop",
        "slice", "reverse", "count", "starts_with", "ends_with", "replace",
        "upper", "lower", "trim", "split", "join", "sum", "average", "abs",
        "min", "max", "clamp", "lerp", "sqrt", "floor", "ceil", "round", "sign",
    }
    candidates = sorted({
        token.value for token in tokens
        if token.kind == "IDENT" and token.value != unknown and token.value not in reserved
    })
    if kind == "function":
        builtins = (
            "print", "assert", "range", "len", "concat", "repeat_value", "is_empty",
            "clear", "push", "insert", "pop", "remove_at", "extend", "copy", "contains",
            "index_of", "any", "all", "sorted", "unique", "first", "last", "take",
            "drop", "slice", "reverse", "count", "starts_with", "ends_with",
            "replace", "upper", "lower", "trim", "split", "join", "sum",
            "average", "to_int", "to_float", "to_text", "abs", "min", "max", "clamp", "lerp", "sqrt", "floor", "ceil", "round", "sign",
        )
        candidates.extend(name for name in builtins if name != unknown)
    matches = difflib.get_close_matches(unknown, sorted(set(candidates)), n=1, cutoff=0.78)
    if matches:
        return f"{message}. Did you mean {matches[0]!r}?"
    return message


def check_source(source: str, filename: str = "<source>"):
    source_map = SourceMap.from_source(source)
    tokens, parser, statements = parse_source(source, filename)
    try:
        static_check(statements, parser.node_spans)
    except StaticTypeError as error:
        if error.span is not None:
            message = suggest_name(str(error), parser.tokens)
            message = format_diagnostic(source_map, error.span.start, message, filename)
            raise FrostError(message) from error
        raise FrostError(str(error)) from error
    return statements


def _load_file_statements(
    path: Path,
    active: tuple[Path, ...],
    loaded: set[Path],
    node_spans: dict[int, SourceSpan],
    span_sources: dict[int, tuple[SourceMap, str, list[Token]]],
):
    resolved = path.resolve()
    if resolved in active:
        chain = " -> ".join(str(item) for item in (*active, resolved))
        raise FrostError(f"Import cycle detected: {chain}")
    if resolved in loaded:
        return []
    try:
        source = resolved.read_text(encoding="utf-8")
    except OSError as error:
        raise FrostError(f"Cannot read imported module {resolved}: {error}") from error
    source_map = SourceMap.from_source(source)
    tokens, parser, statements = parse_source(source, str(resolved))
    node_spans.update(parser.node_spans)
    for span in parser.node_spans.values():
        span_sources[id(span)] = (source_map, str(resolved), tokens)
    combined = []
    for statement in statements:
        if statement[0] == "import":
            requested = Path(statement[1])
            candidate = requested if requested.suffix else requested.with_suffix(".frost")
            if not candidate.is_absolute():
                candidate = resolved.parent / candidate
            combined.extend(
                _load_file_statements(
                    candidate, (*active, resolved), loaded, node_spans, span_sources
                )
            )
        else:
            combined.append(statement)
    loaded.add(resolved)
    return combined


def load_file(path: str | Path):
    """Load, statically check, and optimize a file with its relative imports."""
    node_spans = {}
    span_sources = {}
    statements = _load_file_statements(Path(path), (), set(), node_spans, span_sources)
    try:
        static_check(statements, node_spans)
    except StaticTypeError as error:
        source_info = span_sources.get(id(error.span)) if error.span is not None else None
        if source_info is not None:
            source_map, filename, tokens = source_info
            message = suggest_name(str(error), tokens)
            message = format_diagnostic(source_map, error.span.start, message, filename)
            raise FrostError(message) from error
        raise FrostError(str(error)) from error
    return optimize(statements)


def run_file(path: str | Path) -> list[str]:
    """Run a .frost entry file with relative module imports."""
    statements = load_file(path)
    functions = {}
    for statement in statements:
        if statement[0] == "function":
            function = statement[1]
            if function.name in functions:
                raise FrostError(f"Function {function.name!r} is already declared")
            functions[function.name] = function
    environment = Environment({})
    output = []
    execute(statements, environment, functions, output)
    return output


def run(source: str, filename: str = "<source>") -> list[str]:
    """Run a source string without resolving file-based imports."""
    statements = optimize(check_source(source, filename))
    functions = {}
    for statement in statements:
        if statement[0] == "function":
            function = statement[1]
            if function.name in functions:
                raise FrostError(f"Function {function.name!r} is already declared")
            functions[function.name] = function
    environment = Environment({})
    output = []
    execute(statements, environment, functions, output)
    return output


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "new":
        try:
            from .project import main as project_main
        except ImportError:
            from project import main as project_main
        return project_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description="Run or statically check a FROST source file.")
    parser.add_argument("source", help="Input .frost source file")
    parser.add_argument("--check", action="store_true", help="Check the program without executing it")
    parser.add_argument("--version", action="version", version=f"FROST {__version__}")
    args = parser.parse_args()
    path = Path(args.source)
    try:
        if args.check:
            load_file(path)
            print(f"FROST check passed: {path}")
            return 0
        for result in run_file(path):
            print(result)
    except (OSError, FrostError) as error:
        print(f"FROST error: {error}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
