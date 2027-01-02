"""Semantics-preserving optimization passes for FROST's immutable IR."""
from __future__ import annotations

import math

from .ir import IRExpr, IRFunction, IRProgram, IRStmt


_INT_MIN = -(2**63)
_INT_MAX = 2**63 - 1


def _constant(value, span=None):
    return IRExpr("constant", value=value, span=span)


def _fold_binary(expression: IRExpr, left: IRExpr, right: IRExpr) -> IRExpr:
    operator = expression.value
    if left.op != "constant" or right.op != "constant":
        return IRExpr("binary", (left, right), operator, expression.span)

    a, b = left.value, right.value
    operations = {
        "+": lambda: a + b,
        "-": lambda: a - b,
        "*": lambda: a * b,
        "/": lambda: a / b,
        "==": lambda: a == b,
        "!=": lambda: a != b,
        "<": lambda: a < b,
        "<=": lambda: a <= b,
        ">": lambda: a > b,
        ">=": lambda: a >= b,
        "and": lambda: a and b,
        "or": lambda: a or b,
    }
    if operator not in operations:
        return IRExpr("binary", (left, right), operator, expression.span)
    try:
        result = operations[operator]()
    except (ArithmeticError, OverflowError, TypeError, ValueError):
        return IRExpr("binary", (left, right), operator, expression.span)
    if isinstance(result, int) and not isinstance(result, bool) and not (_INT_MIN <= result <= _INT_MAX):
        return IRExpr("binary", (left, right), operator, expression.span)
    if isinstance(result, float) and not math.isfinite(result):
        return IRExpr("binary", (left, right), operator, expression.span)
    return _constant(result, expression.span)


def optimize_expression(expression: IRExpr) -> IRExpr:
    """Fold safe constants using an explicit stack, even for very deep trees."""
    results: dict[int, IRExpr] = {}
    pending: list[tuple[IRExpr, int]] = [(expression, 0)]

    while pending:
        node, stage = pending.pop()
        op = node.op
        if op == "constant" or op == "load":
            results[id(node)] = node
            continue

        if op == "unary":
            child = node.args[0]
            if stage == 0:
                pending.append((node, 1))
                pending.append((child, 0))
                continue
            operand = results[id(child)]
            if operand.op == "constant":
                value = operand.value
                if node.value == "-" and isinstance(value, (int, float)) and not isinstance(value, bool):
                    result = -value
                    if isinstance(result, int) and not (_INT_MIN <= result <= _INT_MAX):
                        results[id(node)] = IRExpr("unary", (operand,), node.value, node.span)
                    else:
                        results[id(node)] = _constant(result, node.span)
                    continue
                if node.value == "not" and isinstance(value, bool):
                    results[id(node)] = _constant(not value, node.span)
                    continue
            results[id(node)] = IRExpr("unary", (operand,), node.value, node.span)
            continue

        if op == "binary":
            left_node, right_node = node.args
            if stage == 0:
                pending.append((node, 1))
                pending.append((left_node, 0))
                continue
            left = results[id(left_node)]
            if stage == 1:
                if node.value == "and" and left.op == "constant" and left.value is False:
                    results[id(node)] = _constant(False, node.span)
                    continue
                if node.value == "or" and left.op == "constant" and left.value is True:
                    results[id(node)] = _constant(True, node.span)
                    continue
                pending.append((node, 2))
                pending.append((right_node, 0))
                continue
            right = results[id(right_node)]
            if node.value == "and" and left.op == "constant" and left.value is True:
                results[id(node)] = right
            elif node.value == "or" and left.op == "constant" and left.value is False:
                results[id(node)] = right
            else:
                results[id(node)] = _fold_binary(node, left, right)
            continue

        children = tuple(item for item in node.args if isinstance(item, IRExpr))
        if stage == 0:
            pending.append((node, 1))
            pending.extend((child, 0) for child in reversed(children))
            continue
        optimized = tuple(results[id(child)] for child in children)
        if op in ("list", "index", "call"):
            results[id(node)] = IRExpr(op, optimized, node.value, node.span)
        else:
            results[id(node)] = node

    return results[id(expression)]


def optimize_statements(statements: tuple[IRStmt, ...]) -> tuple[IRStmt, ...]:
    optimized = []
    for statement in statements:
        op = statement.op
        if op == "declare":
            name, expression, annotation = statement.args
            optimized.append(IRStmt(op, (name, optimize_expression(expression), annotation), statement.span))
        elif op == "assign":
            name, expression = statement.args
            optimized.append(IRStmt(op, (name, optimize_expression(expression)), statement.span))
        elif op == "print":
            optimized.append(IRStmt("print", (tuple(optimize_expression(item) for item in statement.args[0]),), statement.span))
        elif op in ("return", "evaluate"):
            optimized.append(IRStmt(op, (optimize_expression(statement.args[0]),), statement.span))
        elif op == "block":
            optimized.append(IRStmt("block", (optimize_statements(statement.args[0]),), statement.span))
        elif op == "if":
            condition = optimize_expression(statement.args[0])
            then_body = optimize_statements(statement.args[1])
            else_body = optimize_statements(statement.args[2])
            if condition.op == "constant" and isinstance(condition.value, bool):
                selected = then_body if condition.value else else_body
                if selected:
                    optimized.append(IRStmt("block", (selected,), statement.span))
            else:
                optimized.append(IRStmt("if", (condition, then_body, else_body), statement.span))
        elif op == "while":
            condition = optimize_expression(statement.args[0])
            body = optimize_statements(statement.args[1])
            if condition.op == "constant" and condition.value is False:
                continue
            optimized.append(IRStmt("while", (condition, body), statement.span))
        elif op == "for_each":
            name, iterable, body = statement.args
            optimized.append(IRStmt(op, (name, optimize_expression(iterable), optimize_statements(body)), statement.span))
        elif op == "function":
            function = statement.args[0]
            optimized.append(IRStmt("function", (IRFunction(
                function.name, function.parameters, function.return_type,
                optimize_statements(function.body),
            ),), statement.span))
        else:
            optimized.append(statement)
    return tuple(optimized)


def optimize(program: IRProgram) -> IRProgram:
    """Return a new optimized IR program; the input remains unchanged."""
    return IRProgram(optimize_statements(program.statements))
