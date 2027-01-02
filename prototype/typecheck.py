"""Conservative static type checker for the FROST reference prototype."""
from __future__ import annotations

from contextvars import ContextVar

UNKNOWN = "Unknown"
NUMERIC = {"Int", "Float"}
INT_MIN = -(2 ** 63)
INT_MAX = (2 ** 63) - 1


class StaticTypeError(Exception):
    """A statically detectable type or name error with optional source span."""

    def __init__(self, message, span=None):
        super().__init__(message)
        self.span = span


_SOURCE_SPANS = ContextVar("frost_source_spans", default=None)


def type_of(value):
    if value is None:
        return "Unit"
    if isinstance(value, bool):
        return "Bool"
    if isinstance(value, int):
        if not INT_MIN <= value <= INT_MAX:
            raise StaticTypeError("Int literal is outside the signed 64-bit range")
        return "Int"
    if isinstance(value, float):
        return "Float"
    if isinstance(value, str):
        return "Text"
    return UNKNOWN


def compatible(expected, actual):
    if expected == actual or (expected == "Float" and actual == "Int") or UNKNOWN in (expected, actual):
        return True
    if expected.startswith("List[") and actual.startswith("List["):
        return compatible(expected[5:-1], actual[5:-1])
    return False


def unify(left, right):
    if left == right:
        return left
    if left in NUMERIC and right in NUMERIC:
        return "Float"
    if UNKNOWN in (left, right):
        return UNKNOWN
    raise StaticTypeError(f"List elements must have compatible types, got {left} and {right}")


def _raise_at(node, message):
    spans = _SOURCE_SPANS.get()
    span = spans.get(id(node)) if spans is not None else None
    raise StaticTypeError(message, span=span)


def infer(expression, environment, functions):
    try:
        return _infer(expression, environment, functions)
    except StaticTypeError as error:
        spans = _SOURCE_SPANS.get()
        if error.span is None and spans is not None:
            error.span = spans.get(id(expression))
        raise


def _infer(expression, environment, functions):
    kind = expression[0]
    if kind == "literal":
        return type_of(expression[1])
    if kind == "list":
        element_type = UNKNOWN
        for item in expression[1]:
            current_type = infer(item, environment, functions)
            element_type = current_type if element_type == UNKNOWN else unify(element_type, current_type)
        return f"List[{element_type}]"
    if kind == "index":
        target_type = infer(expression[1], environment, functions)
        index_type = infer(expression[2], environment, functions)
        if index_type not in ("Int", UNKNOWN):
            raise StaticTypeError("A list or text index must be an Int")
        if target_type == "Text":
            return "Text"
        if target_type.startswith("List["):
            return target_type[5:-1]
        if target_type == UNKNOWN:
            return UNKNOWN
        raise StaticTypeError(f"Cannot index a value of type {target_type}")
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
        if name in ("to_int", "to_float", "to_text"):
            if len(arguments) != 1:
                raise StaticTypeError(f"Function '{name}' expects 1 argument")
            argument_type = infer(arguments[0], environment, functions)
            if name == "to_text":
                return "Text"
            if argument_type not in NUMERIC | {"Text", UNKNOWN}:
                raise StaticTypeError(f"Function '{name}' expects a number or Text value")
            return "Int" if name == "to_int" else "Float"
        if name in ("floor", "ceil", "round"):
            if len(arguments) != 1:
                raise StaticTypeError(f"Function '{name}' expects 1 argument")
            argument_type = infer(arguments[0], environment, functions)
            if argument_type not in NUMERIC | {UNKNOWN}:
                raise StaticTypeError(f"Function '{name}' expects a number")
            return "Int"
        if name == "sign":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'sign' expects 1 argument")
            argument_type = infer(arguments[0], environment, functions)
            if argument_type not in NUMERIC | {UNKNOWN}:
                raise StaticTypeError("Function 'sign' expects a number")
            return "Int"
        if name == "sqrt":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'sqrt' expects 1 argument")
            argument_type = infer(arguments[0], environment, functions)
            if argument_type not in NUMERIC | {UNKNOWN}:
                raise StaticTypeError("Function 'sqrt' expects a number")
            return "Float"
        if name == "abs":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'abs' expects 1 argument")
            argument_type = infer(arguments[0], environment, functions)
            if argument_type not in NUMERIC | {UNKNOWN}:
                raise StaticTypeError("Function 'abs' expects a number")
            return argument_type
        if name in ("min", "max"):
            if len(arguments) < 2:
                raise StaticTypeError(f"Function '{name}' expects at least 2 arguments")
            result_type = UNKNOWN
            for argument in arguments:
                argument_type = infer(argument, environment, functions)
                if argument_type not in NUMERIC | {UNKNOWN}:
                    raise StaticTypeError(f"Function '{name}' expects numeric arguments")
                if result_type == UNKNOWN:
                    result_type = argument_type
                elif argument_type != UNKNOWN:
                    result_type = unify(result_type, argument_type)
            return result_type
        if name == "lerp":
            if len(arguments) != 3:
                raise StaticTypeError("Function 'lerp' expects 3 arguments")
            for argument in arguments:
                argument_type = infer(argument, environment, functions)
                if argument_type not in NUMERIC | {UNKNOWN}:
                    raise StaticTypeError("Function 'lerp' expects numeric arguments")
            return "Float"
        if name == "clamp":
            if len(arguments) != 3:
                raise StaticTypeError("Function 'clamp' expects 3 arguments")
            result_type = UNKNOWN
            for argument in arguments:
                argument_type = infer(argument, environment, functions)
                if argument_type not in NUMERIC | {UNKNOWN}:
                    raise StaticTypeError("Function 'clamp' expects numeric arguments")
                if result_type == UNKNOWN:
                    result_type = argument_type
                elif argument_type != UNKNOWN:
                    result_type = unify(result_type, argument_type)
            return result_type
        if name in ("sum", "average"):
            if len(arguments) != 1:
                raise StaticTypeError(f"Function '{name}' expects 1 argument")
            list_type = infer(arguments[0], environment, functions)
            if list_type == UNKNOWN:
                return "Float" if name == "average" else UNKNOWN
            if not list_type.startswith("List["):
                raise StaticTypeError(f"Function '{name}' expects a numeric list")
            element_type = list_type[5:-1]
            if element_type not in NUMERIC | {UNKNOWN}:
                raise StaticTypeError(f"Function '{name}' expects a numeric list")
            if name == "average":
                return "Float"
            return element_type
        if name in ("upper", "lower", "trim"):
            if len(arguments) != 1:
                raise StaticTypeError(f"Function '{name}' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type not in ("Text", UNKNOWN):
                raise StaticTypeError(f"Function '{name}' expects a Text argument")
            return "Text"
        if name == "split":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'split' expects 2 arguments")
            for argument in arguments:
                argument_type = infer(argument, environment, functions)
                if argument_type not in ("Text", UNKNOWN):
                    raise StaticTypeError("Function 'split' expects Text arguments")
            return "List[Text]"
        if name == "join":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'join' expects 2 arguments")
            list_type = infer(arguments[0], environment, functions)
            separator_type = infer(arguments[1], environment, functions)
            if list_type != UNKNOWN and not (list_type.startswith("List[") and list_type[5:-1] in ("Text", UNKNOWN)):
                raise StaticTypeError("Function 'join' expects List[Text] as its first argument")
            if separator_type not in ("Text", UNKNOWN):
                raise StaticTypeError("Function 'join' expects Text as its second argument")
            return "Text"
        if name in ("starts_with", "ends_with", "replace"):
            expected = 3 if name == "replace" else 2
            if len(arguments) != expected:
                raise StaticTypeError(f"Function '{name}' expects {expected} arguments")
            for argument in arguments:
                argument_type = infer(argument, environment, functions)
                if argument_type not in ("Text", UNKNOWN):
                    raise StaticTypeError(f"Function '{name}' expects Text arguments")
            return "Text" if name == "replace" else "Bool"
        if name == "contains":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'contains' expects 2 arguments")
            target_type = infer(arguments[0], environment, functions)
            value_type = infer(arguments[1], environment, functions)
            if target_type == "Text":
                if value_type not in ("Text", UNKNOWN):
                    raise StaticTypeError("Function 'contains' expects Text as its second argument")
                return "Bool"
            if target_type.startswith("List["):
                element_type = target_type[5:-1]
                if element_type != UNKNOWN and value_type not in (element_type, UNKNOWN) and not (element_type in NUMERIC and value_type in NUMERIC):
                    raise StaticTypeError(f"Function 'contains' expects a {element_type} list element")
                return "Bool"
            if target_type == UNKNOWN:
                return "Bool"
            raise StaticTypeError("Function 'contains' expects Text or a list as its first argument")
        if name == "range":
            if len(arguments) not in (1, 2, 3):
                raise StaticTypeError("Function 'range' expects 1, 2, or 3 arguments")
            for argument in arguments:
                argument_type = infer(argument, environment, functions)
                if argument_type not in ("Int", UNKNOWN):
                    raise StaticTypeError("Function 'range' expects Int arguments")
            return "List[Int]"
        if name == "index_of":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'index_of' expects 2 arguments")
            target_type = infer(arguments[0], environment, functions)
            value_type = infer(arguments[1], environment, functions)
            if target_type == "Text":
                if value_type not in ("Text", UNKNOWN):
                    raise StaticTypeError("Function 'index_of' expects Text as its second argument")
                return "Int"
            if target_type.startswith("List["):
                element_type = target_type[5:-1]
                if element_type != UNKNOWN and not compatible(element_type, value_type):
                    raise StaticTypeError("Function 'index_of' expects a compatible list element")
                return "Int"
            if target_type == UNKNOWN:
                return "Int"
            raise StaticTypeError("Function 'index_of' expects Text or a list")
        if name in ("any", "all"):
            if len(arguments) != 1:
                raise StaticTypeError(f"Function '{name}' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type not in ("List[Bool]", "List[Unknown]", UNKNOWN):
                raise StaticTypeError(f"Function '{name}' expects List[Bool]")
            return "Bool"
        if name == "extend":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'extend' expects 2 arguments")
            target_type = infer(arguments[0], environment, functions)
            source_type = infer(arguments[1], environment, functions)
            if target_type != UNKNOWN and not target_type.startswith("List["):
                raise StaticTypeError("Function 'extend' expects two lists")
            if source_type != UNKNOWN and not source_type.startswith("List["):
                raise StaticTypeError("Function 'extend' expects two lists")
            if target_type.startswith("List[") and source_type.startswith("List[") and not compatible(target_type[5:-1], source_type[5:-1]):
                raise StaticTypeError("Function 'extend' requires compatible list element types")
            if target_type == "List[Unknown]" and source_type.startswith("List[") and arguments[0][0] == "variable":
                environment[arguments[0][1]] = source_type
            return "Unit"
        if name == "sorted":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'sorted' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type != UNKNOWN and not value_type.startswith("List["):
                raise StaticTypeError("Function 'sorted' expects a list")
            if value_type.startswith("List[") and value_type[5:-1] not in NUMERIC | {"Text", UNKNOWN}:
                raise StaticTypeError("Function 'sorted' supports lists of numbers or text")
            return value_type
        if name == "unique":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'unique' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type != UNKNOWN and not value_type.startswith("List["):
                raise StaticTypeError("Function 'unique' expects a list")
            return value_type
        if name in ("first", "last"):
            if len(arguments) != 1:
                raise StaticTypeError(f"Function '{name}' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type == "Text":
                return "Text"
            if value_type.startswith("List["):
                return value_type[5:-1]
            if value_type == UNKNOWN:
                return UNKNOWN
            raise StaticTypeError(f"Function '{name}' expects text or a list")
        if name in ("take", "drop"):
            if len(arguments) != 2:
                raise StaticTypeError(f"Function '{name}' expects 2 arguments")
            value_type = infer(arguments[0], environment, functions)
            amount_type = infer(arguments[1], environment, functions)
            if value_type not in ("Text", UNKNOWN) and not value_type.startswith("List["):
                raise StaticTypeError(f"Function '{name}' expects text or a list")
            if amount_type not in ("Int", UNKNOWN):
                raise StaticTypeError(f"Function '{name}' count must be an Int")
            return value_type
        if name == "slice":
            if len(arguments) != 3:
                raise StaticTypeError("Function 'slice' expects 3 arguments")
            value_type = infer(arguments[0], environment, functions)
            start_type = infer(arguments[1], environment, functions)
            end_type = infer(arguments[2], environment, functions)
            if value_type not in ("Text", UNKNOWN) and not value_type.startswith("List["):
                raise StaticTypeError("Function 'slice' expects text or a list")
            if start_type not in ("Int", UNKNOWN) or end_type not in ("Int", UNKNOWN):
                raise StaticTypeError("Function 'slice' start and end indexes must be Int")
            return value_type
        if name == "reverse":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'reverse' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type == "Text" or value_type == UNKNOWN:
                return value_type
            if value_type.startswith("List["):
                return value_type
            raise StaticTypeError("Function 'reverse' expects text or a list")
        if name == "count":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'count' expects 2 arguments")
            target_type = infer(arguments[0], environment, functions)
            value_type = infer(arguments[1], environment, functions)
            if target_type == "Text":
                if value_type not in ("Text", UNKNOWN):
                    raise StaticTypeError("Function 'count' expects Text as its second argument")
                return "Int"
            if target_type.startswith("List["):
                element_type = target_type[5:-1]
                if element_type != UNKNOWN and value_type not in (element_type, UNKNOWN) and not (element_type in NUMERIC and value_type in NUMERIC):
                    raise StaticTypeError("Function 'count' expects a compatible list element")
                return "Int"
            if target_type == UNKNOWN:
                return "Int"
            raise StaticTypeError("Function 'count' expects Text or a list as its first argument")
        if name == "assert":
            if len(arguments) not in (1, 2):
                raise StaticTypeError("Function 'assert' expects 1 or 2 arguments")
            condition_type = infer(arguments[0], environment, functions)
            if condition_type not in ("Bool", UNKNOWN):
                raise StaticTypeError("Function 'assert' condition must be Bool")
            if len(arguments) == 2:
                message_type = infer(arguments[1], environment, functions)
                if message_type not in ("Text", UNKNOWN):
                    raise StaticTypeError("Function 'assert' message must be Text")
            return "Unit"
        if name == "is_empty":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'is_empty' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type != "Text" and not value_type.startswith("List[") and value_type != UNKNOWN:
                raise StaticTypeError("Function 'is_empty' expects text or a list")
            return "Bool"
        if name == "clear":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'clear' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type != UNKNOWN and not value_type.startswith("List["):
                raise StaticTypeError("Function 'clear' expects a list")
            return "Unit"
        if name == "concat":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'concat' expects 2 arguments")
            left_type = infer(arguments[0], environment, functions)
            right_type = infer(arguments[1], environment, functions)
            if left_type == "Text" and right_type in ("Text", UNKNOWN):
                return "Text"
            if right_type == "Text" and left_type == UNKNOWN:
                return "Text"
            if left_type.startswith("List[") and right_type.startswith("List["):
                left_element, right_element = left_type[5:-1], right_type[5:-1]
                if not compatible(left_element, right_element):
                    raise StaticTypeError("Function 'concat' expects compatible list element types")
                return left_type if left_element != UNKNOWN else right_type
            if left_type == UNKNOWN or right_type == UNKNOWN:
                return UNKNOWN
            raise StaticTypeError("Function 'concat' expects two Text values or two compatible lists")
        if name == "repeat_value":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'repeat_value' expects 2 arguments")
            value_type = infer(arguments[0], environment, functions)
            count_type = infer(arguments[1], environment, functions)
            if value_type != "Text" and not value_type.startswith("List[") and value_type != UNKNOWN:
                raise StaticTypeError("Function 'repeat' expects text or a list")
            if count_type not in ("Int", UNKNOWN):
                raise StaticTypeError("Function 'repeat' count must be an Int")
            return value_type
        if name == "copy":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'copy' expects 1 argument")
            value_type = infer(arguments[0], environment, functions)
            if value_type != "Text" and not value_type.startswith("List[") and value_type != UNKNOWN:
                raise StaticTypeError("Function 'copy' expects text or a list")
            return value_type
        if name == "len":
            if len(arguments) != 1:
                raise StaticTypeError("Function 'len' expects 1 argument")
            argument_type = infer(arguments[0], environment, functions)
            if argument_type != "Text" and not argument_type.startswith("List[") and argument_type != UNKNOWN:
                raise StaticTypeError("Function 'len' expects text or a list")
            return "Int"
        if name == "insert":
            if len(arguments) != 3:
                raise StaticTypeError("Function 'insert' expects 3 arguments")
            list_type = infer(arguments[0], environment, functions)
            index_type = infer(arguments[1], environment, functions)
            value_type = infer(arguments[2], environment, functions)
            if list_type != UNKNOWN and not list_type.startswith("List["):
                raise StaticTypeError("Function 'insert' expects a list as its first argument")
            if index_type not in ("Int", UNKNOWN):
                raise StaticTypeError("Function 'insert' index must be an Int")
            if list_type.startswith("List[") and not compatible(list_type[5:-1], value_type):
                raise StaticTypeError(f"Cannot insert {value_type} into {list_type}")
            if list_type == "List[Unknown]" and arguments[0][0] == "variable" and value_type != UNKNOWN:
                environment[arguments[0][1]] = f"List[{value_type}]"
            return "Unit"
        if name in ("pop", "remove_at"):
            expected = 1 if name == "pop" else 2
            if len(arguments) != expected:
                raise StaticTypeError(f"Function '{name}' expects {expected} argument(s)")
            list_type = infer(arguments[0], environment, functions)
            if list_type != UNKNOWN and not list_type.startswith("List["):
                raise StaticTypeError(f"Function '{name}' expects a list")
            if name == "remove_at":
                index_type = infer(arguments[1], environment, functions)
                if index_type not in ("Int", UNKNOWN):
                    raise StaticTypeError("Function 'remove_at' index must be an Int")
            return list_type[5:-1] if list_type.startswith("List[") else UNKNOWN
        if name == "push":
            if len(arguments) != 2:
                raise StaticTypeError("Function 'push' expects 2 arguments")
            list_type = infer(arguments[0], environment, functions)
            value_type = infer(arguments[1], environment, functions)
            if list_type != UNKNOWN and not list_type.startswith("List["):
                raise StaticTypeError("Function 'push' expects a list as its first argument")
            if list_type.startswith("List[") and not compatible(list_type[5:-1], value_type):
                raise StaticTypeError(f"Cannot push {value_type} into {list_type}")
            if list_type == "List[Unknown]" and arguments[0][0] == "variable" and value_type != UNKNOWN:
                environment[arguments[0][1]] = f"List[{value_type}]"
            return "Unit"
        if name not in functions:
            raise StaticTypeError(f"Unknown function {name!r}")
        parameter_types, return_type = functions[name]
        if len(arguments) != len(parameter_types):
            raise StaticTypeError(f"Function {name!r} expects {len(parameter_types)} arguments, got {len(arguments)}")
        for index, argument in enumerate(arguments):
            actual = infer(argument, environment, functions)
            expected = parameter_types[index]
            if expected is not None and not compatible(expected, actual):
                raise StaticTypeError(f"Argument {index + 1} to {name!r} must be {expected}, got {actual}")
        return return_type or UNKNOWN
    if kind == "unary":
        _, operator, operand_expr = expression
        if operator == "-" and operand_expr == ("literal", 2 ** 63):
            return "Int"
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
            numeric_pair = left in NUMERIC and right in NUMERIC
            if not numeric_pair and not compatible(left, right):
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


def always_returns(statements):
    for statement in statements:
        if statement[0] == "return":
            return True
        if statement[0] == "if":
            _, _, then_body, else_body = statement
            if else_body and always_returns(then_body) and always_returns(else_body):
                return True
    return False


def check_block(statements, environment, functions, in_function=False, return_type=None, declared_names=None):
    # `environment` contains visible names; `declared_names` tracks only this
    # lexical scope so local declarations may shadow outer bindings.
    if declared_names is None:
        declared_names = set(environment)
    for statement in statements:
        kind = statement[0]
        if kind == "function":
            continue
        if kind == "let":
            _, name, expression, annotation = statement
            if name in declared_names:
                raise StaticTypeError(f"Variable {name!r} is already declared")
            actual = infer(expression, environment, functions)
            if annotation is not None and not compatible(annotation, actual):
                _raise_at(expression, f"Variable {name!r} is declared {annotation} but initialized with {actual}")
            environment[name] = annotation or actual
            declared_names.add(name)
        elif kind in ("set", "assign"):
            if kind == "set":
                _, name, expression = statement
                annotation = None
            else:
                _, name, expression, annotation = statement
            actual = infer(expression, environment, functions)
            if name not in environment:
                if kind == "set":
                    raise StaticTypeError(f"Cannot assign to unknown variable {name!r}")
                if annotation is not None and not compatible(annotation, actual):
                    _raise_at(expression, f"Variable {name!r} is declared {annotation} but initialized with {actual}")
                environment[name] = annotation or actual
            else:
                expected = environment[name]
                if annotation is not None and expected != annotation:
                    raise StaticTypeError(f"Variable {name!r} already has type {expected}, not {annotation}")
                if not compatible(expected, actual):
                    _raise_at(expression, f"Cannot assign {actual} to variable {name!r} of type {expected}")
                if expected == "Unknown":
                    environment[name] = actual
        elif kind == "print":
            raw_values = statement[1]
            expressions = (raw_values,) if isinstance(raw_values, tuple) and raw_values and isinstance(raw_values[0], str) else raw_values
            for expression in expressions:
                printed_type = infer(expression, environment, functions)
                if printed_type == "Unit":
                    _raise_at(expression, "Cannot print a Unit value")
        elif kind == "expression":
            infer(statement[1], environment, functions)
        elif kind == "return":
            if not in_function:
                raise StaticTypeError("'return' can only be used inside a function")
            actual = infer(statement[1], environment, functions)
            if return_type is not None and not compatible(return_type, actual):
                _raise_at(statement[1], f"Function must return {return_type}, got {actual}")
        elif kind == "if":
            _, condition, then_body, else_body = statement
            condition_type = infer(condition, environment, functions)
            if condition_type not in ("Bool", UNKNOWN):
                _raise_at(condition, "An if condition must be a boolean")
            left_env = dict(environment)
            right_env = dict(environment)
            left_locals = {item[1] for item in then_body if item[0] in ("let", "assign") and item[1] not in environment}
            right_locals = {item[1] for item in else_body if item[0] in ("let", "assign") and item[1] not in environment}
            check_block(then_body, left_env, functions, in_function, return_type, set())
            check_block(else_body, right_env, functions, in_function, return_type, set())
            for name in environment:
                if name in left_locals or name in right_locals:
                    continue
                if name in left_env and name in right_env and left_env[name] == right_env[name]:
                    environment[name] = left_env[name]
                elif name in left_env or name in right_env:
                    environment[name] = UNKNOWN
        elif kind == "while":
            _, condition, body = statement
            condition_type = infer(condition, environment, functions)
            if condition_type not in ("Bool", UNKNOWN):
                _raise_at(condition, "A while condition must be a boolean")
            loop_env = dict(environment)
            loop_locals = {item[1] for item in body if item[0] in ("let", "assign") and item[1] not in environment}
            check_block(body, loop_env, functions, in_function, return_type, set())
            for name in environment:
                if name in loop_locals:
                    continue
                if name in loop_env and loop_env[name] == environment[name]:
                    continue
                if name in loop_env:
                    environment[name] = UNKNOWN
        elif kind == "for":
            _, name, iterable, body = statement
            iterable_type = infer(iterable, environment, functions)
            if iterable_type == "Text":
                item_type = "Text"
            elif iterable_type.startswith("List["):
                item_type = iterable_type[5:-1]
            elif iterable_type == UNKNOWN:
                item_type = UNKNOWN
            else:
                _raise_at(iterable, "A for loop requires a list or text value")
            loop_env = dict(environment)
            loop_env[name] = item_type
            check_block(body, loop_env, functions, in_function, return_type, {name})


def collect_return_types(statements, environment, functions):
    """Collect return expression types while respecting sequential local bindings."""
    found = []
    for statement in statements:
        kind = statement[0]
        if kind == "let":
            _, name, expression, annotation = statement
            actual = infer(expression, environment, functions)
            environment[name] = annotation or actual
        elif kind in ("set", "assign"):
            if kind == "set":
                _, name, expression = statement
            else:
                _, name, expression, annotation = statement
            actual = infer(expression, environment, functions)
            if name not in environment:
                environment[name] = annotation or actual
            elif environment[name] == UNKNOWN:
                environment[name] = actual
        elif kind == "return":
            found.append(infer(statement[1], environment, functions))
        elif kind == "if":
            _, condition, then_body, else_body = statement
            infer(condition, environment, functions)
            found.extend(collect_return_types(then_body, dict(environment), functions))
            found.extend(collect_return_types(else_body, dict(environment), functions))
        elif kind == "while":
            _, condition, body = statement
            infer(condition, environment, functions)
            found.extend(collect_return_types(body, dict(environment), functions))
        elif kind == "for":
            _, name, iterable, body = statement
            iterable_type = infer(iterable, environment, functions)
            if iterable_type == "Text":
                item_type = "Text"
            elif iterable_type.startswith("List["):
                item_type = iterable_type[5:-1]
            else:
                item_type = UNKNOWN
            loop_env = dict(environment)
            loop_env[name] = item_type
            found.extend(collect_return_types(body, loop_env, functions))
    return found

def merge_return_types(name, return_types, has_fallthrough):
    if has_fallthrough:
        return_types = list(return_types) + ["Unit"]
    known = [value for value in return_types if value != UNKNOWN]
    if not known:
        return UNKNOWN
    result = known[0]
    for current in known[1:]:
        if result == current:
            continue
        if result in NUMERIC and current in NUMERIC:
            result = "Float"
            continue
        raise StaticTypeError(f"Function {name!r} has inconsistent return types: {result} and {current}")
    return result


def _check(statements):
    function_nodes = []
    functions = {}
    for statement in statements:
        if statement[0] == "function":
            function = statement[1]
            if function.name in functions:
                raise StaticTypeError(f"Function {function.name!r} is already declared")
            function_nodes.append(function)
            functions[function.name] = (
                function.parameter_types,
                function.return_type or UNKNOWN,
            )

    # Infer obvious top-level declarations before checking function bodies.
    globals_env = {}
    for statement in statements:
        if statement[0] in ("let", "assign"):
            if statement[0] == "let":
                _, name, expression, annotation = statement
            else:
                _, name, expression, annotation = statement
            try:
                inferred = infer(expression, globals_env, functions)
            except StaticTypeError:
                inferred = UNKNOWN
            globals_env[name] = annotation or inferred

    # Resolve unannotated function return types iteratively so forward calls
    # can use the return type inferred from a later declaration.
    for _ in range(max(1, len(function_nodes) + 1)):
        changed = False
        for function in function_nodes:
            if function.return_type is not None:
                continue
            local_env = dict(globals_env)
            local_env.update({
                parameter: parameter_type or UNKNOWN
                for parameter, parameter_type in zip(function.parameters, function.parameter_types)
            })
            try:
                return_types = collect_return_types(function.body, local_env, functions)
            except StaticTypeError:
                continue
            inferred_return = merge_return_types(
                function.name,
                return_types,
                bool(return_types) and not always_returns(function.body),
            )
            if not return_types:
                inferred_return = "Unit"
            old_signature = functions[function.name]
            if inferred_return != UNKNOWN and old_signature[1] != inferred_return:
                functions[function.name] = (old_signature[0], inferred_return)
                changed = True
        if not changed:
            break

    globals_env = {}
    check_block(statements, globals_env, functions)

    # Validate each body using final globals and the inferred or annotated
    # return contract.
    for function in function_nodes:
        local_env = dict(globals_env)
        local_env.update({
            parameter: parameter_type or UNKNOWN
            for parameter, parameter_type in zip(function.parameters, function.parameter_types)
        })
        return_type = functions[function.name][1]
        check_block(
            function.body,
            local_env,
            functions,
            in_function=True,
            return_type=return_type,
            declared_names=set(function.parameters),
        )
        if return_type not in (UNKNOWN, "Unit") and not always_returns(function.body):
            raise StaticTypeError(f"Function {function.name!r} must return {return_type} on every path")


def check(statements, source_spans=None):
    """Check a program and attach the narrowest available expression span to errors."""
    token = _SOURCE_SPANS.set(source_spans)
    try:
        return _check(statements)
    finally:
        _SOURCE_SPANS.reset(token)
