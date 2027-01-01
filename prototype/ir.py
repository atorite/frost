"""Backend-neutral intermediate representation for FROST.

The IR deliberately contains no C syntax or interpreter runtime objects. It is
an immutable, normalized representation shared by future compiler backends.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class IRSourceSpan:
    start: int
    end: int
    line: int
    column: int


@dataclass(frozen=True)
class IRExpr:
    op: str
    args: tuple[Any, ...] = ()
    value: Any = None
    span: IRSourceSpan | None = None


@dataclass(frozen=True)
class IRStmt:
    op: str
    args: tuple[Any, ...] = ()
    span: IRSourceSpan | None = None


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


def lower_expression(node: tuple, spans: dict[int, Any] | None = None) -> IRExpr:
    """Lower one parser expression tuple and retain its source span."""
    spans = spans or {}
    source_span = spans.get(id(node))
    span = IRSourceSpan(source_span.start, source_span.end, source_span.line, source_span.column) if source_span else None
    op = node[0]
    if op == "literal":
        return IRExpr("constant", value=node[1], span=span)
    if op == "variable":
        return IRExpr("load", value=node[1], span=span)
    if op == "list":
        return IRExpr("list", tuple(lower_expression(item, spans) for item in node[1]), span=span)
    if op == "index":
        return IRExpr("index", (lower_expression(node[1], spans), lower_expression(node[2], spans)), span=span)
    if op == "unary":
        return IRExpr("unary", (lower_expression(node[2], spans),), value=node[1], span=span)
    if op == "binary":
        return IRExpr(
            "binary",
            (lower_expression(node[2], spans), lower_expression(node[3], spans)),
            value=node[1],
            span=span,
        )
    if op == "call":
        callee = node[1]
        if callee[0] != "variable":
            raise ValueError("FROST IR currently requires named function calls")
        return IRExpr(
            "call",
            tuple(lower_expression(arg, spans) for arg in node[2]),
            value=callee[1],
            span=span,
        )
    raise ValueError(f"Unsupported FROST expression node: {op!r}")


def lower_statement(statement: tuple, spans: dict[int, Any] | None = None) -> IRStmt:
    """Lower one parser statement tuple and recursively retain source spans."""
    spans = spans or {}
    source_span = spans.get(id(statement))
    span = IRSourceSpan(source_span.start, source_span.end, source_span.line, source_span.column) if source_span else None
    op = statement[0]
    if op == "let":
        return IRStmt("declare", (statement[1], lower_expression(statement[2], spans), statement[3]), span=span)
    if op == "set":
        return IRStmt("assign", (statement[1], lower_expression(statement[2], spans)), span=span)
    if op == "print":
        raw_values = statement[1]
        expressions = (raw_values,) if isinstance(raw_values, tuple) and raw_values and isinstance(raw_values[0], str) else raw_values
        return IRStmt("print", (tuple(lower_expression(item, spans) for item in expressions),), span=span)
    if op == "return":
        return IRStmt("return", (lower_expression(statement[1], spans),), span=span)
    if op == "expression":
        return IRStmt("evaluate", (lower_expression(statement[1], spans),), span=span)
    if op == "if":
        return IRStmt(
            "if",
            (
                lower_expression(statement[1], spans),
                tuple(lower_statement(item, spans) for item in statement[2]),
                tuple(lower_statement(item, spans) for item in statement[3]),
            ),
            span=span,
        )
    if op == "while":
        return IRStmt(
            "while",
            (
                lower_expression(statement[1], spans),
                tuple(lower_statement(item, spans) for item in statement[2]),
            ),
            span=span,
        )
    if op == "for":
        return IRStmt(
            "for_each",
            (
                statement[1],
                lower_expression(statement[2], spans),
                tuple(lower_statement(item, spans) for item in statement[3]),
            ),
            span=span,
        )
    if op in ("break", "continue"):
        return IRStmt(op, span=span)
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
                    tuple(lower_statement(item, spans) for item in function.body),
                ),
            ),
            span=span,
        )
    raise ValueError(f"Unsupported FROST statement node: {op!r}")


def lower(statements: list[tuple] | tuple[tuple, ...], spans: dict[int, Any] | None = None) -> IRProgram:
    """Lower a parsed FROST program into immutable IR with source locations."""
    return IRProgram(tuple(lower_statement(statement, spans) for statement in statements))


def parse_to_ir(source: str) -> IRProgram:
    """Parse and statically validate source, then lower it into IR."""
    from .frost import Parser, SourceMap, lex
    from .frost import format_diagnostic
    from .typecheck import StaticTypeError, check

    source_map = SourceMap.from_source(source)
    parser = Parser(lex(source), source_map=source_map)
    parsed = parser.parse()
    try:
        check(parsed, parser.node_spans)
    except StaticTypeError as error:
        if error.span is None:
            raise
        raise StaticTypeError(
            format_diagnostic(source_map, error.span.start, str(error))
        ) from error
    return lower(parsed, parser.node_spans)
