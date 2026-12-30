"""Small, conservative static type checker for the FROST reference prototype.

The checker intentionally reports only facts it can prove. Function parameters
and function return values are currently inferred as Unknown until explicit
function type annotations are introduced.
"""
from __future__ import annotations

UNKNOWN = "Unknown"
NUMERIC = {"Int", "Float"}


class StaticTypeError(Exception):
    """A statically detectable type or name error."""


def type_of(value):
    if value is None:
        return "Unit"
    if isinstance(value, bool):
        return "Bool"
    if isinstance(value, int):
        return "Int"
    if isinstance(value, float):
        return "Float"
    if isinstance(value, str):
        return "Text"
    return UNKNOWN


def compatible(expected, actual):
    return expected == actual or (expected == "Float" and actual == "Int") or UNKNOWN in (expected, actual)


def infer(expression, environment, functions):
    kind = expression[0]
    if kind == "literal":
        return type_of(expression[1])
    if kind == "variable":
        name = expression[1]
        if name not in environment:
            raise StaticTypeError(f"Unknown variable {name!r}")
        return environment[name]
    if kind == "call":
        _, callee, arguments = expression
        if callee[0] != "variable":
            raise StaticTypeError("Only named functions can be called")
        name = callee[1]
        if name not in functions:
            raise StaticTypeError(f"Unknown function {name!r}")
        expected = functions[name]
        if len(arguments) != expected:
            raise StaticTypeError(f"Function {name!r} expects {expected} arguments, got {len(arguments)}")
        for argument in arguments:
            infer(argument, environment, functions)
        return UNKNOWN
    if kind == "unary":
        _, operator, operand_expr = expression
        operand = infer(operand_expr, environment, functions)
        if operator == "not":
            if operand not in ("Bool", UNKNOWN):
                raise StaticTypeError("Unary 'not' requires a boolean")
            return "Bool"
        if operand not in NUMERIC | {UNKNOWN}:
            raise StaticTypeError(f"Unary '{operator}' requires a number")
        return operand
    if kind == "binary":
        _, operator, left_expr, right_expr = expression
        left = infer(left_expr, environment, functions)
        right = infer(right_expr, environment, functions)
        if operator in ("and", "or"):
            if left not in ("Bool", UNKNOWN) or right not in ("Bool", UNKNOWN):
                raise StaticTypeError(f"Operator '{operator}' requires booleans")
            return "Bool"
        if operator in ("==", "!="):
            if not compatible(left, right):
                raise StaticTypeError(f"Cannot compare {left} with {right}")
            return "Bool"
        if operator in ("<", "<=", ">", ">="):
            numeric = left in NUMERIC | {UNKNOWN} and right in NUMERIC | {UNKNOWN}
            textual = left in ("Text", UNKNOWN) and right in ("Text", UNKNOWN)
            if not (numeric or textual):
                raise StaticTypeError(f"Operator '{operator}' requires two numbers or two text values")
            return "Bool"
        if operator == "+" and (left == "Text" or right == "Text"):
            if left in ("Text", UNKNOWN) and right in ("Text", UNKNOWN):
                return "Text" if left == right == "Text" else UNKNOWN
            raise StaticTypeError("Operator '+' requires two numbers or two text values")
        if left not in NUMERIC | {UNKNOWN} or right not in NUMERIC | {UNKNOWN}:
            raise StaticTypeError(f"Operator '{operator}' requires numbers")
        if operator == "/":
            return "Float"
        return "Float" if "Float" in (left, right) else (UNKNOWN if UNKNOWN in (left, right) else "Int")
    raise StaticTypeError(f"Unknown expression node {kind!r}")


def check_block(statements, environment, functions, in_function=False):
    for statement in statements:
        kind = statement[0]
        if kind == "function":
            continue
        if kind == "let":
            _, name, expression = statement
            if name in environment:
                raise StaticTypeError(f"Variable {name!r} is already declared")
            environment[name] = infer(expression, environment, functions)
        elif kind == "set":
            _, name, expression = statement
            if name not in environment:
                raise StaticTypeError(f"Cannot assign to unknown variable {name!r}")
            actual = infer(expression, environment, functions)
            expected = environment[name]
            if not compatible(expected, actual):
                raise StaticTypeError(f"Cannot assign {actual} to variable {name!r} of type {expected}")
            if expected == "Unknown":
                environment[name] = actual
        elif kind == "print":
            infer(statement[1], environment, functions)
        elif kind == "expression":
            infer(statement[1], environment, functions)
        elif kind == "return":
            if not in_function:
                raise StaticTypeError("'return' can only be used inside a function")
            infer(statement[1], environment, functions)
        elif kind == "if":
            _, condition, then_body, else_body = statement
            condition_type = infer(condition, environment, functions)
            if condition_type not in ("Bool", UNKNOWN):
                raise StaticTypeError("An if condition must be a boolean")
            left_env = dict(environment)
            right_env = dict(environment)
            check_block(then_body, left_env, functions, in_function)
            check_block(else_body, right_env, functions, in_function)
            for name in environment:
                if name in left_env and name in right_env and left_env[name] == right_env[name]:
                    environment[name] = left_env[name]
                elif name in left_env or name in right_env:
                    environment[name] = UNKNOWN
        elif kind == "while":
            _, condition, body = statement
            condition_type = infer(condition, environment, functions)
            if condition_type not in ("Bool", UNKNOWN):
                raise StaticTypeError("A while condition must be a boolean")
            loop_env = dict(environment)
            check_block(body, loop_env, functions, in_function)
            for name in environment:
                if name in loop_env and loop_env[name] == environment[name]:
                    continue
                if name in loop_env:
                    environment[name] = UNKNOWN


def check(statements):
    functions = {}
    for statement in statements:
        if statement[0] == "function":
            function = statement[1]
            if function.name in functions:
                raise StaticTypeError(f"Function {function.name!r} is already declared")
            functions[function.name] = len(function.parameters)

    globals_env = {}
    check_block(statements, globals_env, functions)

    # Check function bodies after collecting global declarations so functions
    # may refer to globals declared later in the file.
    for statement in statements:
        if statement[0] == "function":
            function = statement[1]
            local_env = dict(globals_env)
            local_env.update({parameter: UNKNOWN for parameter in function.parameters})
            check_block(function.body, local_env, functions, in_function=True)
