#!/usr/bin/env python3
"""Reference interpreter for the experimental FROST 0.1 syntax.

This is a small executable specification for language experiments, not the
production compiler. Keep behavior explicit and covered by tests.
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


TOKEN_RE = re.compile(
    r'(?P<SPACE>[ \t]+)|'
    r'(?P<COMMENT>\#[^\n]*)|'
    r'(?P<NUMBER>\d+(?:\.\d+)?)|'
    r'(?P<STRING>"(?:\\.|[^"\\])*")|'
    r'(?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)|'
    r'(?P<OP>[+*/=()-])|'
    r'(?P<SEMICOLON>;)|'
    r'(?P<NEWLINE>\n)|'
    r'(?P<OTHER>.)'
)


class FrostError(Exception):
    """An error in FROST source or its evaluation."""


def lex(source: str) -> list[Token]:
    tokens: list[Token] = []
    line = column = 1
    for match in TOKEN_RE.finditer(source):
        kind = match.lastgroup
        value = match.group()
        if kind in ("SPACE", "COMMENT"):
            pass
        elif kind == "NEWLINE":
            tokens.append(Token(kind, value, line, column))
            line += 1
            column = 1
            continue
        elif kind == "OTHER":
            raise FrostError(f"Unexpected character {value!r} at {line}:{column}")
        else:
            tokens.append(Token(kind, value, line, column))
        column += len(value)
    tokens.append(Token("EOF", "", line, column))
    return tokens


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0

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

    def expect_operator(self, value: str, message: str) -> None:
        token = self.take("OP")
        if token.value != value:
            raise FrostError(f"{message} at {token.line}:{token.column}")

    def parse(self):
        statements = []
        self.skip_separators()
        while self.current().kind != "EOF":
            statements.append(self.statement())
            if self.current().kind not in ("NEWLINE", "SEMICOLON", "EOF"):
                token = self.current()
                raise FrostError(f"Expected a statement separator at {token.line}:{token.column}")
            self.skip_separators()
        return statements

    def statement(self):
        token = self.current()
        if token.kind == "IDENT" and token.value == "let":
            self.take()
            name = self.take("IDENT").value
            self.expect_operator("=", "Expected '=' after variable name")
            return ("let", name, self.expression())
        if token.kind == "IDENT" and token.value == "print":
            self.take()
            self.expect_operator("(", "Expected '(' after print")
            value = self.expression()
            self.expect_operator(")", "Expected ')' after print expression")
            return ("print", value)
        raise FrostError(f"Unknown statement {token.value!r} at {token.line}:{token.column}")

    def expression(self, minimum_precedence: int = 0):
        token = self.take()
        if token.kind == "NUMBER":
            left = ("literal", float(token.value) if "." in token.value else int(token.value))
        elif token.kind == "STRING":
            try:
                left = ("literal", ast.literal_eval(token.value))
            except (SyntaxError, ValueError) as error:
                raise FrostError(f"Invalid text literal at {token.line}:{token.column}") from error
        elif token.kind == "IDENT":
            left = ("variable", token.value)
        elif token.kind == "OP" and token.value in ("+", "-"):
            left = ("unary", token.value, self.expression(3))
        elif token.kind == "OP" and token.value == "(":
            left = self.expression()
            self.expect_operator(")", "Expected ')'")
        else:
            raise FrostError(f"Expected an expression at {token.line}:{token.column}")

        precedence = {"+": 1, "-": 1, "*": 2, "/": 2}
        while self.current().kind == "OP" and self.current().value in precedence:
            operator = self.current().value
            level = precedence[operator]
            if level < minimum_precedence:
                break
            self.take()
            right = self.expression(level + 1)
            left = ("binary", operator, left, right)
        return left


def evaluate(expression, environment):
    kind = expression[0]
    if kind == "literal":
        return expression[1]
    if kind == "variable":
        name = expression[1]
        if name not in environment:
            raise FrostError(f"Unknown variable {name!r}")
        return environment[name]
    if kind == "unary":
        _, operator, operand_expr = expression
        operand = evaluate(operand_expr, environment)
        if isinstance(operand, bool) or not isinstance(operand, (int, float)):
            raise FrostError(f"Unary '{operator}' requires a number")
        return operand if operator == "+" else -operand

    _, operator, left_expr, right_expr = expression
    left = evaluate(left_expr, environment)
    right = evaluate(right_expr, environment)
    try:
        if operator == "+":
            return left + right
        if operator == "-":
            return left - right
        if operator == "*":
            return left * right
        if operator == "/":
            return left / right
    except (TypeError, ZeroDivisionError) as error:
        raise FrostError(f"Invalid operation: {error}") from error
    raise FrostError(f"Unsupported operator {operator!r}")


def run(source: str) -> list[str]:
    statements = Parser(lex(source)).parse()
    environment = {}
    output = []
    for statement in statements:
        if statement[0] == "let":
            _, name, expression = statement
            if name in environment:
                raise FrostError(f"Variable {name!r} is already declared")
            environment[name] = evaluate(expression, environment)
        else:
            output.append(str(evaluate(statement[1], environment)))
    return output


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python prototype/frost.py <file.frost>", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        results = run(path.read_text(encoding="utf-8"))
        for result in results:
            print(result)
    except (OSError, FrostError) as error:
        print(f"FROST error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
