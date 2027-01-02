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
    """Lower expression trees iteratively so nesting cannot exhaust Python's stack."""
    spans = spans or {}
    results: dict[int, IRExpr] = {}
    pending: list[tuple[tuple, bool]] = [(node, False)]

    def source_span_for(item: tuple) -> IRSourceSpan | None:
        source_span = spans.get(id(item))
        if source_span is None:
            return None
        return IRSourceSpan(
            source_span.start, source_span.end,
            source_span.line, source_span.column,
        )

    while pending:
        current, expanded = pending.pop()
        op = current[0]
        if not expanded:
            pending.append((current, True))
            if op == "list":
                pending.extend((child, False) for child in reversed(current[1]))
            elif op == "index":
                pending.append((current[2], False))
                pending.append((current[1], False))
            elif op == "unary":
                pending.append((current[2], False))
            elif op == "binary":
                pending.append((current[3], False))
                pending.append((current[2], False))
            elif op == "call":
                callee = current[1]
                if callee[0] != "variable":
                    raise ValueError("FROST IR currently requires named function calls")
                pending.extend((child, False) for child in reversed(current[2]))
            elif op not in ("literal", "variable"):
                raise ValueError(f"Unsupported FROST expression node: {op!r}")
            continue

        span = source_span_for(current)
        if op == "literal":
            result = IRExpr("constant", value=current[1], span=span)
        elif op == "variable":
            result = IRExpr("load", value=current[1], span=span)
        elif op == "list":
            result = IRExpr("list", tuple(results[id(child)] for child in current[1]), span=span)
        elif op == "index":
            result = IRExpr(
                "index",
                (results[id(current[1])], results[id(current[2])]),
                span=span,
            )
        elif op == "unary":
            result = IRExpr("unary", (results[id(current[2])],), value=current[1], span=span)
        elif op == "binary":
            result = IRExpr(
                "binary",
                (results[id(current[2])], results[id(current[3])]),
                value=current[1],
                span=span,
            )
        else:  # call
            result = IRExpr(
                "call",
                tuple(results[id(child)] for child in current[2]),
                value=current[1][1],
                span=span,
            )
        results[id(current)] = result

    return results[id(node)]
def lower_statement(statement: tuple, spans: dict[int, Any] | None = None) -> IRStmt:
    """Lower nested statements iteratively while preserving source locations."""
    spans = spans or {}
    results: dict[int, IRStmt] = {}
    pending: list[tuple[tuple, bool]] = [(statement, False)]

    def source_span_for(item: tuple) -> IRSourceSpan | None:
        source_span = spans.get(id(item))
        if source_span is None:
            return None
        return IRSourceSpan(
            source_span.start, source_span.end,
            source_span.line, source_span.column,
        )

    while pending:
        current, expanded = pending.pop()
        op = current[0]
        if not expanded:
            pending.append((current, True))
            if op == "if":
                pending.extend((child, False) for child in reversed(current[3]))
                pending.extend((child, False) for child in reversed(current[2]))
            elif op in ("while",):
                pending.extend((child, False) for child in reversed(current[2]))
            elif op == "for":
                pending.extend((child, False) for child in reversed(current[3]))
            elif op == "function":
                pending.extend((child, False) for child in reversed(current[1].body))
            elif op not in ("let", "set", "print", "return", "expression", "break", "continue"):
                raise ValueError(f"Unsupported FROST statement node: {op!r}")
            continue

        span = source_span_for(current)
        if op == "let":
            result = IRStmt("declare", (current[1], lower_expression(current[2], spans), current[3]), span=span)
        elif op == "set":
            result = IRStmt("assign", (current[1], lower_expression(current[2], spans)), span=span)
        elif op == "print":
            raw_values = current[1]
            expressions = (
                (raw_values,)
                if isinstance(raw_values, tuple) and raw_values and isinstance(raw_values[0], str)
                else raw_values
            )
            result = IRStmt(
                "print",
                (tuple(lower_expression(item, spans) for item in expressions),),
                span=span,
            )
        elif op == "return":
            result = IRStmt("return", (lower_expression(current[1], spans),), span=span)
        elif op == "expression":
            result = IRStmt("evaluate", (lower_expression(current[1], spans),), span=span)
        elif op == "if":
            result = IRStmt(
                "if",
                (
                    lower_expression(current[1], spans),
                    tuple(results[id(item)] for item in current[2]),
                    tuple(results[id(item)] for item in current[3]),
                ),
                span=span,
            )
        elif op == "while":
            result = IRStmt(
                "while",
                (
                    lower_expression(current[1], spans),
                    tuple(results[id(item)] for item in current[2]),
                ),
                span=span,
            )
        elif op == "for":
            result = IRStmt(
                "for_each",
                (
                    current[1],
                    lower_expression(current[2], spans),
                    tuple(results[id(item)] for item in current[3]),
                ),
                span=span,
            )
        elif op in ("break", "continue"):
            result = IRStmt(op, span=span)
        else:  # function
            function = current[1]
            parameters = tuple(
                IRParameter(name, type_name)
                for name, type_name in zip(function.parameters, function.parameter_types)
            )
            result = IRStmt(
                "function",
                (
                    IRFunction(
                        function.name,
                        parameters,
                        function.return_type,
                        tuple(results[id(item)] for item in function.body),
                    ),
                ),
                span=span,
            )
        results[id(current)] = result

    return results[id(statement)]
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
