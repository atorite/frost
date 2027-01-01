"""Semantics-preserving optimization passes for FROST's immutable IR."""
from __future__ import annotations

import math
from dataclasses import replace
from .ir import IRExpr, IRProgram, IRStmt


_INT_MIN = -(2**63)
_INT_MAX = 2**63 - 1


def _constant(value, span=None):
    return IRExpr("constant", value=value, span=span)


def optimize_expression(expression: IRExpr) -> IRExpr:
    """Fold safe constant expressions without evaluating unreachable operands."""
    if expression.op == "unary":
        operand = optimize_expression(expression.args[0])
        if operand.op == "constant":
            value = operand.value
            try:
                if expression.value == "-" and isinstance(value, int) and not isinstance(value, bool):
                    result = -value
                elif expression.value == "-" and isinstance(value, (int, float)) and not isinstance(value, bool):
                    result = -value
                elif expression.value == "not" and isinstance(value, bool):
                    result = not value
                else:
                    return IRExpr("unary", (operand,), expression.value, expression.span)
                if isinstance(result, int) and not isinstance(result, bool) and not (_INT_MIN <= result <= _INT_MAX):
                    return IRExpr("unary", (operand,), expression.value, expression.span)
                return _constant(result, expression.span)
            except (ArithmeticError, OverflowError):
                return IRExpr("unary", (operand,), expression.value, expression.span)
        return IRExpr("unary", (operand,), expression.value, expression.span)

    if expression.op == "binary":
        left = optimize_expression(expression.args[0])
        operator = expression.value
        if operator == "and" and left.op == "constant" and left.value is False:
            return _constant(False, expression.span)
        if operator == "or" and left.op == "constant" and left.value is True:
            return _constant(True, expression.span)
        if operator == "and" and left.op == "constant" and left.value is True:
            return optimize_expression(expression.args[1])
        if operator == "or" and left.op == "constant" and left.value is False:
            return optimize_expression(expression.args[1])
        right = optimize_expression(expression.args[1])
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

    if expression.op in ("list",):
        return IRExpr(expression.op, tuple(optimize_expression(item) for item in expression.args), expression.value, expression.span)
    if expression.op == "index":
        return IRExpr("index", tuple(optimize_expression(item) for item in expression.args), expression.value, expression.span)
    if expression.op == "call":
        return IRExpr("call", tuple(optimize_expression(item) for item in expression.args), expression.value, expression.span)
    return expression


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
            from .ir import IRFunction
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
