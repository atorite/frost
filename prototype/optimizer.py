"""Semantics-preserving constant folding for the FROST prototype AST."""
from __future__ import annotations

from dataclasses import replace

INT_MIN = -(2 ** 63)
INT_MAX = (2 ** 63) - 1


def fold_expression(expression):
    kind = expression[0]
    if kind in ("literal", "variable"):
        return expression
    if kind == "list":
        return ("list", tuple(fold_expression(item) for item in expression[1]))
    if kind == "index":
        target = fold_expression(expression[1])
        index = fold_expression(expression[2])
        if target[0] == "literal" and index[0] == "literal":
            value, position = target[1], index[1]
            if isinstance(position, int) and not isinstance(position, bool) and position >= 0:
                try:
                    return ("literal", value[position])
                except (IndexError, TypeError):
                    pass
        return ("index", target, index)
    if kind == "call":
        return ("call", fold_expression(expression[1]), tuple(fold_expression(arg) for arg in expression[2]))
    if kind == "unary":
        _, operator, operand = expression
        operand = fold_expression(operand)
        if operand[0] == "literal":
            value = operand[1]
            if operator == "not" and isinstance(value, bool):
                return ("literal", not value)
            if operator in ("+", "-") and isinstance(value, (int, float)) and not isinstance(value, bool):
                result = value if operator == "+" else -value
                if type(result) is int and not INT_MIN <= result <= INT_MAX:
                    return ("unary", operator, operand)
                return ("literal", result)
        return ("unary", operator, operand)
    if kind == "binary":
        _, operator, left, right = expression
        left = fold_expression(left)
        if operator == "and" and left == ("literal", False):
            return ("literal", False)
        if operator == "or" and left == ("literal", True):
            return ("literal", True)
        right = fold_expression(right)
        if left[0] != "literal" or right[0] != "literal":
            return ("binary", operator, left, right)
        a, b = left[1], right[1]
        try:
            if operator == "and" and isinstance(a, bool) and isinstance(b, bool):
                return ("literal", a and b)
            if operator == "or" and isinstance(a, bool) and isinstance(b, bool):
                return ("literal", a or b)
            if operator in ("==", "!="):
                numeric = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in (a, b))
                equal = a == b if numeric else (type(a) is type(b) and a == b)
                return ("literal", equal if operator == "==" else not equal)
            if operator in ("<", "<=", ">", ">="):
                numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b))
                textual = all(isinstance(v, str) for v in (a, b))
                if numeric or textual:
                    result = {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[operator]
                    return ("literal", result)
            if operator == "+":
                if isinstance(a, bool) or isinstance(b, bool):
                    return ("binary", operator, left, right)
                if (isinstance(a, (int, float)) and isinstance(b, (int, float))) or (isinstance(a, str) and isinstance(b, str)):
                    result = a + b
                    if type(result) is int and not INT_MIN <= result <= INT_MAX:
                        return ("binary", operator, left, right)
                    return ("literal", result)
            if operator in ("-", "*", "/"):
                if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b)):
                    if operator == "-":
                        result = a - b
                        if type(result) is int and not INT_MIN <= result <= INT_MAX:
                            return ("binary", operator, left, right)
                        return ("literal", result)
                    if operator == "*":
                        result = a * b
                        if type(result) is int and not INT_MIN <= result <= INT_MAX:
                            return ("binary", operator, left, right)
                        return ("literal", result)
                    if operator == "/" and b != 0: return ("literal", a / b)
        except (ArithmeticError, TypeError, ValueError):
            pass
        return ("binary", operator, left, right)
    return expression


def optimize_statements(statements):
    optimized = []
    for statement in statements:
        kind = statement[0]
        if kind == "function":
            function = statement[1]
            optimized_function = replace(function, body=tuple(optimize_statements(function.body)))
            optimized.append(("function", optimized_function))
        elif kind == "let":
            optimized.append(("let", statement[1], fold_expression(statement[2]), statement[3]))
        elif kind == "set":
            optimized.append(("set", statement[1], fold_expression(statement[2])))
        elif kind == "print":
            raw_values = statement[1]
            if isinstance(raw_values, tuple) and raw_values and isinstance(raw_values[0], str):
                optimized.append(("print", fold_expression(raw_values)))
            else:
                optimized.append(("print", tuple(fold_expression(item) for item in raw_values)))
        elif kind == "return":
            optimized.append(("return", fold_expression(statement[1])))
        elif kind == "expression":
            optimized.append(("expression", fold_expression(statement[1])))
        elif kind == "if":
            _, condition, then_body, else_body = statement
            condition = fold_expression(condition)
            if condition[0] == "literal" and isinstance(condition[1], bool):
                if condition[1]:
                    optimized.append(("if", condition, tuple(optimize_statements(then_body)), ()))
                else:
                    optimized.append(("if", condition, (), tuple(optimize_statements(else_body))))
            else:
                optimized.append((
                    "if", condition,
                    tuple(optimize_statements(then_body)),
                    tuple(optimize_statements(else_body)),
                ))
        elif kind == "while":
            _, condition, body = statement
            condition = fold_expression(condition)
            if condition == ("literal", False):
                continue
            optimized.append(("while", condition, tuple(optimize_statements(body))))
        elif kind == "for":
            optimized.append(("for", statement[1], fold_expression(statement[2]), tuple(optimize_statements(statement[3]))))
        else:
            optimized.append(statement)
    return optimized


def optimize(statements):
    """Return a new optimized statement list without mutating the input AST."""
    return optimize_statements(statements)
