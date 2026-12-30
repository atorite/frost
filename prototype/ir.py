"""Backend-neutral intermediate representation for FROST.

The IR deliberately contains no C syntax or interpreter runtime objects. It is
an immutable, normalized representation shared by future compiler backends.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class IRExpr:
    op: str
    args: tuple[Any, ...] = ()
    value: Any = None


@dataclass(frozen=True)
class IRStmt:
    op: str
    args: tuple[Any, ...] = ()


@dataclass(frozen=True)
class IRParameter:
    name: str
    type_name: str | None = None


@dataclass(frozen=True)
class IRFunction:
    name: str
    parameters: tuple[IRParameter, ...]
    return_type: str | None
    body: tuple[IRStmt, ...]


@dataclass(frozen=True)
class IRProgram:
    statements: tuple[IRStmt, ...]


def lower_expression(node: tuple) -> IRExpr:
    """Lower one parser expression tuple into a backend-neutral IR expression."""
    op = node[0]
    if op == "literal":
        return IRExpr("constant", value=node[1])
    if op == "variable":
        return IRExpr("load", value=node[1])
    if op == "list":
        return IRExpr("list", tuple(lower_expression(item) for item in node[1]))
    if op == "index":
        return IRExpr("index", (lower_expression(node[1]), lower_expression(node[2])))
    if op == "unary":
        return IRExpr("unary", (lower_expression(node[2]),), value=node[1])
    if op == "binary":
        return IRExpr(
            "binary",
            (lower_expression(node[2]), lower_expression(node[3])),
            value=node[1],
        )
    if op == "call":
        callee = node[1]
        if callee[0] != "variable":
            raise ValueError("FROST IR currently requires named function calls")
        return IRExpr(
            "call",
            tuple(lower_expression(arg) for arg in node[2]),
            value=callee[1],
        )
    raise ValueError(f"Unsupported FROST expression node: {op!r}")


def lower_statement(statement: tuple) -> IRStmt:
    """Lower one parser statement tuple, recursively lowering nested blocks."""
    op = statement[0]
    if op == "let":
        return IRStmt("declare", (statement[1], lower_expression(statement[2]), statement[3]))
    if op == "set":
        return IRStmt("assign", (statement[1], lower_expression(statement[2])))
    if op == "print":
        return IRStmt("print", (lower_expression(statement[1]),))
    if op == "return":
        return IRStmt("return", (lower_expression(statement[1]),))
    if op == "expression":
        return IRStmt("evaluate", (lower_expression(statement[1]),))
    if op == "if":
        return IRStmt(
            "if",
            (
                lower_expression(statement[1]),
                tuple(lower_statement(item) for item in statement[2]),
                tuple(lower_statement(item) for item in statement[3]),
            ),
        )
    if op == "while":
        return IRStmt(
            "while",
            (
                lower_expression(statement[1]),
                tuple(lower_statement(item) for item in statement[2]),
            ),
        )
    if op == "for":
        return IRStmt(
            "for_each",
            (
                statement[1],
                lower_expression(statement[2]),
                tuple(lower_statement(item) for item in statement[3]),
            ),
        )
    if op in ("break", "continue"):
        return IRStmt(op)
    if op == "function":
        function = statement[1]
        parameters = tuple(
            IRParameter(name, type_name)
            for name, type_name in zip(function.parameters, function.parameter_types)
        )
        return IRStmt(
            "function",
            (
                IRFunction(
                    function.name,
                    parameters,
                    function.return_type,
                    tuple(lower_statement(item) for item in function.body),
                ),
            ),
        )
    raise ValueError(f"Unsupported FROST statement node: {op!r}")


def lower(statements: list[tuple] | tuple[tuple, ...]) -> IRProgram:
    """Lower a parsed FROST program into immutable IR."""
    return IRProgram(tuple(lower_statement(statement) for statement in statements))


def parse_to_ir(source: str) -> IRProgram:
    """Parse and statically validate source, then lower it into IR."""
    from .frost import Parser, lex
    from .typecheck import check

    parsed = Parser(lex(source)).parse()
    check(parsed)
    return lower(parsed)
