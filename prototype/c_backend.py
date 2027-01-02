"""Experimental C11 backend for FROST's explicitly typed numeric subset."""
from __future__ import annotations

import json
import math

from .typecheck import StaticTypeError, check as static_check
from .ir import IRProgram, lower
from .ir_optimizer import optimize as optimize_ir


class CodegenError(Exception):
    """The current native backend cannot compile a valid FROST construct."""


def c_string_literal(value: str) -> str:
    """Encode FROST Text as portable UTF-8 bytes in a C string literal."""
    if "\x00" in value:
        raise CodegenError("Native Text literals cannot contain NUL characters")
    pieces = []
    for byte in value.encode("utf-8"):
        if byte == 0x22:
            pieces.append('\\"')
        elif byte == 0x5C:
            pieces.append('\\\\')
        elif byte == 0x0A:
            pieces.append('\\n')
        elif byte == 0x0D:
            pieces.append('\\r')
        elif byte == 0x09:
            pieces.append('\\t')
        elif 0x20 <= byte <= 0x7E:
            pieces.append(chr(byte))
        else:
            pieces.append(f"\\{byte:03o}")
    return '"' + "".join(pieces) + '"'
def c_type(name):
    mapping = {"Int": "long long", "Float": "double", "Bool": "bool", "Text": "const char *", "Unit": "void"}
    if name not in mapping:
        raise CodegenError(f"Native C backend does not yet support type {name}")
    return mapping[name]


class IRGenerator:
    """Generate C directly from optimized immutable IR nodes."""

    def __init__(self, program: IRProgram):
        self.program = program
        self.functions = {}
        self.global_types = {}
        self.loop_counter = 0
        for statement in program.statements:
            if statement.op == "function":
                function = statement.args[0]
                if function.return_type is None or any(p.type_name is None for p in function.parameters):
                    raise CodegenError(
                        f"Function {function.name!r} needs explicit parameter and return types for native compilation"
                    )
                self.functions[function.name] = (
                    tuple(p.type_name for p in function.parameters),
                    function.return_type,
                )
        self._collect_globals()

    def _infer(self, expression, environment):
        op = expression.op
        if op == "constant":
            value = expression.value
            if value is None:
                return "Unit"
            if isinstance(value, bool):
                return "Bool"
            if isinstance(value, int):
                return "Int"
            if isinstance(value, float):
                return "Float"
            return "Text"
        if op == "list":
            element_type = "Unknown"
            for item in expression.args:
                current = self._infer(item, environment)
                element_type = current if element_type == "Unknown" else (element_type if element_type == current else "Float")
            return f"List[{element_type}]"
        if op == "index":
            target_type = self._infer(expression.args[0], environment)
            self._infer(expression.args[1], environment)
            if target_type.startswith("List["):
                return target_type[5:-1]
            if target_type == "Text":
                if self._infer(expression.args[1], environment) != "Int":
                    raise CodegenError("Native Text indexes must be Int values")
                return "Text"
            raise CodegenError(f"Cannot index native value of type {target_type}")
        if op == "load":
            if expression.value not in environment:
                raise CodegenError(f"Unknown variable {expression.value!r}")
            return environment[expression.value]
        if op == "unary":
            operand = self._infer(expression.args[0], environment)
            return "Bool" if expression.value == "not" else operand
        if op == "binary":
            left = self._infer(expression.args[0], environment)
            right = self._infer(expression.args[1], environment)
            operator = expression.value
            if operator in ("==", "!=", "<", "<=", ">", ">=", "and", "or"):
                if left == "Text" or right == "Text":
                    if left != "Text" or right != "Text" or operator in ("and", "or"):
                        raise CodegenError("Native Text comparisons require two Text values")
                return "Bool"
            if operator == "/":
                return "Float"
            if operator == "+" and (left == "Text" or right == "Text"):
                if left != "Text" or right != "Text":
                    raise CodegenError("Native Text concatenation requires two Text values")
                return "Text"
            return "Float" if "Float" in (left, right) else "Int"
        if op == "call":
            name = expression.value
            if name == "is_empty":
                if len(expression.args) != 1 or self._infer(expression.args[0], environment) != "Text":
                    raise CodegenError("Native is_empty(...) currently expects exactly one Text argument")
                return "Bool"
            if name == "repeat_value":
                if len(expression.args) != 2 or self._infer(expression.args[0], environment) != "Text" or self._infer(expression.args[1], environment) != "Int":
                    raise CodegenError("Native repeat_value(...) currently expects Text and Int arguments")
                return "Text"
            if name == "len":
                if len(expression.args) != 1 or self._infer(expression.args[0], environment) != "Text":
                    raise CodegenError("Native len(...) currently expects exactly one Text argument")
                return "Int"
            if name in ("contains", "starts_with", "ends_with"):
                if len(expression.args) != 2:
                    raise CodegenError(f"{name}(...) expects exactly two arguments")
                if any(self._infer(arg, environment) != "Text" for arg in expression.args):
                    raise CodegenError(f"Native {name}(...) currently requires two Text arguments")
                return "Bool"
            if name == "index_of":
                if len(expression.args) != 2 or any(self._infer(arg, environment) != "Text" for arg in expression.args):
                    raise CodegenError("Native index_of(...) currently expects exactly two Text arguments")
                return "Int"
            if name == "count":
                if len(expression.args) != 2 or any(self._infer(arg, environment) != "Text" for arg in expression.args):
                    raise CodegenError("Native count(...) currently expects exactly two Text arguments")
                return "Int"
            if name == "range":
                return "List[Int]"
            if name == "to_text":
                if len(expression.args) != 1:
                    raise CodegenError("to_text(...) expects exactly one argument")
                argument_type = self._infer(expression.args[0], environment)
                if argument_type not in ("Int", "Bool", "Text"):
                    raise CodegenError(
                        "Native to_text(...) currently supports Int, Bool, and Text values"
                    )
                return "Text"
            if name in ("to_int", "to_float"):
                if len(expression.args) != 1:
                    raise CodegenError(f"{name}(...) expects exactly one argument")
                argument_type = self._infer(expression.args[0], environment)
                if argument_type not in ("Int", "Float"):
                    raise CodegenError(f"Native {name}(...) currently requires a numeric argument")
                return "Int" if name == "to_int" else "Float"
            if name == "assert":
                if len(expression.args) not in (1, 2):
                    raise CodegenError("assert(...) expects one condition and an optional literal Text message")
                if self._infer(expression.args[0], environment) != "Bool":
                    raise CodegenError("assert(...) requires a Bool condition")
                if len(expression.args) == 2 and (expression.args[1].op != "constant" or not isinstance(expression.args[1].value, str)):
                    raise CodegenError("Native assert messages must be Text literals")
                return "Unit"
            if name in ("floor", "ceil", "round"):
                if len(expression.args) != 1:
                    raise CodegenError(f"{name}(...) expects exactly one argument")
                if self._infer(expression.args[0], environment) not in ("Int", "Float"):
                    raise CodegenError(f"{name}(...) requires a numeric argument")
                return "Int"
            if name == "sign":
                if len(expression.args) != 1:
                    raise CodegenError("sign(...) expects exactly one argument")
                if self._infer(expression.args[0], environment) not in ("Int", "Float"):
                    raise CodegenError("sign(...) requires a numeric argument")
                return "Int"
            if name == "sqrt":
                if len(expression.args) != 1:
                    raise CodegenError("sqrt(...) expects exactly one argument")
                if self._infer(expression.args[0], environment) not in ("Int", "Float"):
                    raise CodegenError("sqrt(...) requires a numeric argument")
                return "Float"
            if name == "abs":
                if len(expression.args) != 1:
                    raise CodegenError("abs(...) expects exactly one argument")
                argument_type = self._infer(expression.args[0], environment)
                if argument_type not in ("Int", "Float"):
                    raise CodegenError("abs(...) requires a numeric argument")
                return argument_type
            if name in ("min", "max"):
                if len(expression.args) < 2:
                    raise CodegenError(f"{name}(...) expects at least two arguments")
                argument_types = [self._infer(arg, environment) for arg in expression.args]
                if any(item not in ("Int", "Float") for item in argument_types):
                    raise CodegenError(f"{name}(...) requires numeric arguments")
                return "Float" if "Float" in argument_types else "Int"
            if name == "lerp":
                if len(expression.args) != 3:
                    raise CodegenError("lerp(...) expects exactly three arguments")
                if any(self._infer(arg, environment) not in ("Int", "Float") for arg in expression.args):
                    raise CodegenError("lerp(...) requires numeric arguments")
                return "Float"
            if name == "clamp":
                if len(expression.args) != 3:
                    raise CodegenError("clamp(...) expects exactly three arguments")
                types = [self._infer(arg, environment) for arg in expression.args]
                if any(item not in ("Int", "Float") for item in types):
                    raise CodegenError("clamp(...) requires numeric arguments")
                return "Float" if "Float" in types else "Int"
            if name not in self.functions:
                raise CodegenError(f"Native calls to {name!r} are not supported")
            return self.functions[name][1]
        raise CodegenError(f"Native backend does not support IR expression {op!r}")

    def _has_user_call(self, expression):
        """Return whether an expression can invoke user code with side effects."""
        pending = [expression]
        while pending:
            current = pending.pop()
            if current.op == "call" and current.value in self.functions:
                return True
            pending.extend(child for child in current.args if hasattr(child, "op"))
        return False

    def _require_defined_evaluation_order(self, expressions, context):
        """Reject sibling expressions with multiple unsequenced user-function calls."""
        if sum(self._has_user_call(item) for item in expressions) > 1:
            raise CodegenError(
                f"Native {context} contains multiple user-function calls whose "
                "left-to-right evaluation order is not yet guaranteed"
            )

    def _collect_globals(self):
        for statement in self.program.statements:
            if statement.op == "declare":
                name, expression, annotation = statement.args
                value_type = annotation or self._infer(expression, self.global_types)
                self.global_types[name] = value_type
                c_type(value_type)

    def expression(self, node, environment):
        op = node.op
        if op == "constant":
            value = node.value
            if isinstance(value, bool):
                return "true" if value else "false"
            if isinstance(value, int):
                return "LLONG_MIN" if value == -(2 ** 63) else str(value)
            if isinstance(value, float):
                if math.isnan(value):
                    return "NAN"
                if math.isinf(value):
                    return "INFINITY" if value > 0 else "(-INFINITY)"
                return repr(value)
            if isinstance(value, str):
                return c_string_literal(value)
            if value is None:
                return "0"
            raise CodegenError(f"Unsupported native constant type {type(value).__name__}")
        if op == "load":
            if node.value not in environment:
                raise CodegenError(f"Unknown variable {node.value!r}")
            return "f_" + node.value
        if op == "list":
            raise CodegenError("Native List values are not supported yet")
        if op == "unary":
            if node.value == "-" and node.args[0].op == "constant" and node.args[0].value == 2 ** 63:
                return "LLONG_MIN"
            operand = self.expression(node.args[0], environment)
            if node.value == "not":
                return f"(!{operand})"
            if node.value == "-" and self._infer(node.args[0], environment) == "Int":
                return f"frost_neg((long long)({operand}))"
            return f"({node.value}{operand})"
        if op == "index":
            self._require_defined_evaluation_order(node.args, "index expression")
            target = self.expression(node.args[0], environment)
            index = self.expression(node.args[1], environment)
            return f"frost_text_at({target}, (long long)({index}))"
        if op == "binary":
            if node.value not in ("and", "or"):
                self._require_defined_evaluation_order(node.args, "binary expression")
            left, right = (self.expression(item, environment) for item in node.args)
            operator = node.value
            if self._infer(node.args[0], environment) == "Text" and self._infer(node.args[1], environment) == "Text":
                if operator == "+":
                    return f"frost_text_concat({left}, {right})"
                return f"strcmp({left}, {right}) {operator} 0"
            if operator == "/":
                return f"frost_div((double)({left}), (double)({right}))"
            if operator in ("+", "-", "*") and self._infer(node, environment) == "Int":
                helper = {"+": "frost_add", "-": "frost_sub", "*": "frost_mul"}[operator]
                return f"{helper}((long long)({left}), (long long)({right}))"
            symbol = {"and": "&&", "or": "||"}.get(operator, operator)
            return f"({left} {symbol} {right})"
        if op == "call":
            name = node.value
            self._require_defined_evaluation_order(node.args, f"{name}(...) call")
            if name == "is_empty":
                return f"({self.expression(node.args[0], environment)}[0] == 0)"
            if name == "repeat_value":
                value = self.expression(node.args[0], environment)
                count = self.expression(node.args[1], environment)
                return f"frost_text_repeat({value}, (long long)({count}))"
            if name == "len":
                return f"frost_text_len({self.expression(node.args[0], environment)})"
            if name in ("contains", "starts_with", "ends_with"):
                left, right = (self.expression(arg, environment) for arg in node.args)
                return f"frost_text_{name}({left}, {right})"
            if name == "index_of":
                left, right = (self.expression(arg, environment) for arg in node.args)
                return f"frost_text_index_of({left}, {right})"
            if name == "count":
                left, right = (self.expression(arg, environment) for arg in node.args)
                return f"frost_text_count({left}, {right})"
            if name == "to_text":
                argument = node.args[0]
                value = self.expression(argument, environment)
                argument_type = self._infer(argument, environment)
                if argument_type == "Int":
                    return f"frost_int_to_text((long long)({value}))"
                if argument_type == "Bool":
                    return f"(({value}) ? \"True\" : \"False\")"
                return value
            if name == "to_int":
                argument = node.args[0]
                value = self.expression(argument, environment)
                return value if self._infer(argument, environment) == "Int" else f"frost_to_int((double)({value}))"
            if name == "to_float":
                argument = node.args[0]
                value = self.expression(argument, environment)
                return value if self._infer(argument, environment) == "Float" else f"((double)({value}))"
            if name == "assert":
                condition = self.expression(node.args[0], environment)
                if len(node.args) == 1:
                    message = "FROST assertion failed"
                else:
                    message_node = node.args[1]
                    if message_node.op != "constant" or not isinstance(message_node.value, str):
                        raise CodegenError("Native assert messages must be literal Text values")
                    message = message_node.value
                return f"frost_assert((bool)({condition}), {c_string_literal(message)})"
            if name in ("floor", "ceil", "round"):
                argument = node.args[0]
                value = self.expression(argument, environment)
                if self._infer(argument, environment) == "Int":
                    return value
                return f"frost_{name}((double)({value}))"
            if name == "sign":
                argument = node.args[0]
                value = self.expression(argument, environment)
                if self._infer(argument, environment) == "Int":
                    return f"frost_sign_i((long long)({value}))"
                return f"frost_sign_f((double)({value}))"
            if name == "sqrt":
                value = self.expression(node.args[0], environment)
                return f"frost_sqrt((double)({value}))"
            if name == "abs":
                argument = node.args[0]
                value = self.expression(argument, environment)
                if self._infer(argument, environment) == "Int":
                    return f"frost_abs((long long)({value}))"
                return f"frost_abs_f((double)({value}))"
            if name in ("min", "max"):
                result_type = self._infer(node, environment)
                helper = f"frost_{name}_{'f' if result_type == 'Float' else 'i'}"
                values = [self.expression(arg, environment) for arg in node.args]
                c_cast = "double" if result_type == "Float" else "long long"
                result = f"({c_cast})({values[0]})"
                for value in values[1:]:
                    result = f"{helper}({result}, ({c_cast})({value}))"
                return result
            if name == "lerp":
                values = [self.expression(arg, environment) for arg in node.args]
                return f"frost_lerp_f((double)({values[0]}), (double)({values[1]}), (double)({values[2]}))"
            if name == "clamp":
                result_type = self._infer(node, environment)
                helper = "frost_clamp_f" if result_type == "Float" else "frost_clamp_i"
                cast = "double" if result_type == "Float" else "long long"
                values = [self.expression(arg, environment) for arg in node.args]
                return f"{helper}(({cast})({values[0]}), ({cast})({values[1]}), ({cast})({values[2]}))"
            if name not in self.functions:
                raise CodegenError(f"Native calls to {name!r} are not supported")
            arguments = ", ".join(self.expression(arg, environment) for arg in node.args)
            return f"f_fn_{name}({arguments})"
        raise CodegenError(f"Native backend does not support expression node {op!r}")

    def emit_print(self, expressions, environment, indent):
        pad = " " * indent
        lines = []
        if not expressions:
            return [f'{pad}printf("\\n");']
        for index, expression in enumerate(expressions):
            value_type = self._infer(expression, environment)
            value = self.expression(expression, environment)
            suffix = "\\n" if index == len(expressions) - 1 else " "
            if value_type == "Int":
                lines.append(f'{pad}printf("%lld%s", (long long)({value}), "{suffix}");')
            elif value_type == "Float":
                lines.append(f'{pad}frost_print_float((double)({value}), {1 if index == len(expressions) - 1 else 0});')
                if index < len(expressions) - 1:
                    lines.append(f'{pad}printf(" ");')
            elif value_type == "Bool":
                lines.append(f'{pad}printf("%s%s", ({value}) ? "True" : "False", "{suffix}");')
            elif value_type == "Text":
                lines.append(f'{pad}printf("%s%s", ({value}), "{suffix}");')
            else:
                raise CodegenError(f"Native print does not yet support type {value_type}")
        return lines

    def emit_block(self, statements, environment, indent=4, top_level=False):
        lines = []
        pad = " " * indent
        for statement in statements:
            op = statement.op
            if op == "function":
                continue
            if op == "declare":
                name, expression, annotation = statement.args
                value_type = annotation or self._infer(expression, environment)
                c_type(value_type)
                environment[name] = value_type
                if top_level:
                    lines.append(f"{pad}f_{name} = {self.expression(expression, environment)};")
                else:
                    lines.append(
                        f"{pad}{c_type(value_type)} f_{name} = {self.expression(expression, environment)};"
                    )
            elif op == "assign":
                name, expression = statement.args
                if name not in environment:
                    raise CodegenError(f"Unknown variable {name!r}")
                lines.append(f"{pad}f_{name} = {self.expression(expression, environment)};")
            elif op == "print":
                lines.extend(self.emit_print(statement.args[0], environment, indent))
            elif op == "return":
                expression = statement.args[0]
                if expression.op == "constant" and expression.value is None:
                    lines.append(f"{pad}return;")
                else:
                    lines.append(f"{pad}return {self.expression(expression, environment)};")
            elif op == "evaluate":
                lines.append(f"{pad}{self.expression(statement.args[0], environment)};")
            elif op in ("break", "continue"):
                lines.append(f"{pad}{op};")
            elif op == "block":
                lines.append(f"{pad}{{")
                lines.extend(self.emit_block(statement.args[0], dict(environment), indent + 4))
                lines.append(f"{pad}}}")
            elif op == "if":
                condition, then_body, else_body = statement.args
                lines.append(f"{pad}if ({self.expression(condition, environment)}) {{")
                lines.extend(self.emit_block(then_body, dict(environment), indent + 4))
                if else_body:
                    lines.append(f"{pad}}} else {{")
                    lines.extend(self.emit_block(else_body, dict(environment), indent + 4))
                lines.append(f"{pad}}}")
            elif op == "while":
                condition, body = statement.args
                lines.append(f"{pad}while ({self.expression(condition, environment)}) {{")
                lines.extend(self.emit_block(body, dict(environment), indent + 4))
                lines.append(f"{pad}}}")
            elif op == "for_each":
                name, iterable, body = statement.args
                if iterable.op == "call" and iterable.value == "range":
                    arguments = iterable.args
                    if len(arguments) == 1:
                        start_code, stop_code, step_code = "0", self.expression(arguments[0], environment), "1"
                    elif len(arguments) == 2:
                        start_code, stop_code = (self.expression(arg, environment) for arg in arguments)
                        step_code = "1"
                    elif len(arguments) == 3:
                        start_code, stop_code, step_code = (
                            self.expression(arg, environment) for arg in arguments
                        )
                    else:
                        raise CodegenError("range(...) expects 1, 2, or 3 arguments")
                    loop_id = self.loop_counter
                    self.loop_counter += 1
                    start_name = f"frost_internal_range_start_{loop_id}"
                    stop_name = f"frost_internal_range_stop_{loop_id}"
                    step_name = f"frost_internal_range_step_{loop_id}"
                    index_name = f"f_{name}"
                    count_name = f"frost_internal_range_count_{loop_id}"
                    lines.extend([
                        f"{pad}{{",
                        f"{pad}    long long {start_name} = {start_code};",
                        f"{pad}    long long {stop_name} = {stop_code};",
                        f"{pad}    long long {step_name} = {step_code};",
                        f'{pad}    if ({step_name} == 0) {{ fprintf(stderr, "FROST range step cannot be zero\\n"); exit(1); }}',
                        f"{pad}    long long {count_name} = 0;",
                        f"{pad}    for (long long {index_name} = {start_name}; ({step_name} > 0 ? {index_name} < {stop_name} : {index_name} > {stop_name}); {index_name} = frost_range_advance({index_name}, {step_name})) {{",
                        f'{pad}        if ({count_name}++ >= 100000) {{ fprintf(stderr, "FROST range iteration limit exceeded\\n"); exit(1); }}',
                    ])
                    loop_environment = dict(environment)
                    loop_environment[name] = "Int"
                    lines.extend(self.emit_block(body, loop_environment, indent + 8))
                    lines.extend([f"{pad}    }}", f"{pad}}}"])
                elif self._infer(iterable, environment) == "Text":
                    loop_id = self.loop_counter
                    self.loop_counter += 1
                    source_name = f"frost_internal_text_source_{loop_id}"
                    length_name = f"frost_internal_text_length_{loop_id}"
                    index_name = f"frost_internal_text_index_{loop_id}"
                    count_name = f"frost_internal_text_count_{loop_id}"
                    source_code = self.expression(iterable, environment)
                    lines.extend([
                        f"{pad}{{",
                        f"{pad}    const char *{source_name} = {source_code};",
                        f"{pad}    long long {length_name} = frost_text_len({source_name});",
                        f"{pad}    long long {count_name} = 0;",
                        f"{pad}    for (long long {index_name} = 0; {index_name} < {length_name}; ++{index_name}) {{",
                        f'{pad}        if ({count_name}++ >= 100000) {{ fprintf(stderr, "FROST text iteration limit exceeded\\n"); exit(1); }}',
                        f"{pad}        char *f_{name} = frost_text_alloc(5);",
                        f"{pad}        frost_text_copy_at({source_name}, {index_name}, f_{name});",
                    ])
                    loop_environment = dict(environment)
                    loop_environment[name] = "Text"
                    lines.extend(self.emit_block(body, loop_environment, indent + 8))
                    lines.extend([f"{pad}    }}", f"{pad}}}"])
                else:
                    raise CodegenError("Native for-in loops currently support range(...) or Text values")
            else:
                raise CodegenError(f"Native backend does not yet support statement {op!r}")
        return lines

    def emit_function(self, function):
        return_type = c_type(function.return_type)
        parameters = ", ".join(
            f"{c_type(parameter.type_name)} f_{parameter.name}"
            for parameter in function.parameters
        ) or "void"
        environment = dict(self.global_types)
        environment.update({p.name: p.type_name for p in function.parameters})
        lines = [f"{return_type} f_fn_{function.name}({parameters}) {{"]
        lines.extend(self.emit_block(function.body, environment, 4))
        if function.return_type == "Unit":
            lines.append("    return;")
        lines.append("}")
        return "\n".join(lines)

    def generate(self):
        declarations = [f"{c_type(value_type)} f_{name};" for name, value_type in self.global_types.items()]
        prototypes = []
        definitions = []
        for statement in self.program.statements:
            if statement.op == "function":
                function = statement.args[0]
                return_type = c_type(function.return_type)
                parameters = ", ".join(
                    f"{c_type(p.type_name)} f_{p.name}" for p in function.parameters
                ) or "void"
                prototypes.append(f"{return_type} f_fn_{function.name}({parameters});")
                definitions.append(self.emit_function(function))
        main_lines = self.emit_block(self.program.statements, dict(self.global_types), 4, top_level=True)
        return "\n".join([
            "#include <stdbool.h>", "#include <limits.h>", "#include <math.h>", "#include <stdint.h>", "#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>", "",
            '_Static_assert(LLONG_MAX == 9223372036854775807LL, "FROST requires a 64-bit long long");',
            '_Static_assert(LLONG_MIN == (-9223372036854775807LL - 1LL), "FROST requires a 64-bit long long");',
            "static void frost_print_float(double value, int newline) { char buffer[64]; const char *suffix = newline ? \"\\n\" : \"\"; if (isnan(value)) { printf(\"nan%s\", suffix); return; } snprintf(buffer, sizeof(buffer), \"%.17g\", value); if (isfinite(value) && strchr(buffer, '.') == NULL && strchr(buffer, 'e') == NULL && strchr(buffer, 'E') == NULL) printf(\"%s.0%s\", buffer, suffix); else printf(\"%s%s\", buffer, suffix); }",
            "static char **frost_text_allocations = NULL; static size_t frost_text_allocation_count = 0; static size_t frost_text_capacity = 0;",
            "static char *frost_text_alloc(size_t size) { char *value = (char *)malloc(size); if (value == NULL) { fputs(\"FROST error: Text allocation failed\\n\", stderr); exit(1); } if (frost_text_allocation_count == frost_text_capacity) { size_t next = frost_text_capacity == 0 ? 16 : frost_text_capacity * 2; if (next < frost_text_capacity || next > SIZE_MAX / sizeof(char *)) { free(value); fputs(\"FROST error: Text allocation limit exceeded\\n\", stderr); exit(1); } char **items = (char **)realloc(frost_text_allocations, next * sizeof(char *)); if (items == NULL) { free(value); fputs(\"FROST error: Text allocation failed\\n\", stderr); exit(1); } frost_text_allocations = items; frost_text_capacity = next; } frost_text_allocations[frost_text_allocation_count++] = value; return value; }",
            "static const char *frost_text_repeat(const char *value, long long count) { if (count < 0) { fputs(\"FROST error: repeat_value count cannot be negative\\n\", stderr); exit(1); } size_t characters = 0; for (const unsigned char *p = (const unsigned char *)value; *p; ++p) if ((*p & 0xC0) != 0x80) ++characters; if (characters != 0 && (unsigned long long)count > 100000ULL / characters) { fputs(\"FROST error: repeated Text exceeds maximum collection size\\n\", stderr); exit(1); } size_t width = strlen(value); if (width != 0 && (unsigned long long)count > (SIZE_MAX - 1) / width) { fputs(\"FROST error: repeated Text length overflow\\n\", stderr); exit(1); } size_t total = width * (size_t)count; char *result = frost_text_alloc(total + 1); for (size_t i = 0; i < (size_t)count; ++i) memcpy(result + i * width, value, width); result[total] = 0; return result; }",
            "static const char *frost_text_concat(const char *left, const char *right) { size_t a = strlen(left), b = strlen(right); if (b == SIZE_MAX || a > SIZE_MAX - b - 1) { fputs(\"FROST error: Text length overflow\\n\", stderr); exit(1); } char *result = frost_text_alloc(a + b + 1); memcpy(result, left, a); memcpy(result + a, right, b + 1); return result; }",
            "static const char *frost_int_to_text(long long value) { int width = snprintf(NULL, 0, \"%lld\", value); if (width < 0) { fputs(\"FROST error: Int-to-Text conversion failed\\n\", stderr); exit(1); } char *result = frost_text_alloc((size_t)width + 1); if (snprintf(result, (size_t)width + 1, \"%lld\", value) != width) { fputs(\"FROST error: Int-to-Text conversion failed\\n\", stderr); exit(1); } return result; }",
            "static long long frost_text_len(const char *value) { size_t count = 0; for (const unsigned char *p = (const unsigned char *)value; *p; ++p) if ((*p & 0xC0) != 0x80) { if (count == (size_t)LLONG_MAX) { fputs(\"FROST error: Text length exceeds Int range\\n\", stderr); exit(1); } ++count; } return (long long)count; }",
            "static bool frost_text_contains(const char *value, const char *part) { return strstr(value, part) != NULL; }",
            "static bool frost_text_starts_with(const char *value, const char *prefix) { size_t n = strlen(prefix); return strncmp(value, prefix, n) == 0; }",
            "static bool frost_text_ends_with(const char *value, const char *suffix) { size_t n = strlen(value), m = strlen(suffix); return m <= n && memcmp(value + n - m, suffix, m) == 0; }",
            "static long long frost_text_index_of(const char *value, const char *part) { const char *found = strstr(value, part); if (found == NULL) return -1; long long count = 0; for (const unsigned char *p = (const unsigned char *)value; p < (const unsigned char *)found; ++p) if ((*p & 0xC0) != 0x80) { if (count == LLONG_MAX) { fputs(\"FROST error: Text index exceeds Int range\\n\", stderr); exit(1); } ++count; } return count; }",
            "static long long frost_text_count(const char *value, const char *part) { size_t width = strlen(part); if (width == 0) { fputs(\"FROST error: count cannot search for empty Text\\n\", stderr); exit(1); } long long count = 0; const char *cursor = value; const char *found; while ((found = strstr(cursor, part)) != NULL) { if (count == LLONG_MAX) { fputs(\"FROST error: Text count exceeds Int range\\n\", stderr); exit(1); } ++count; cursor = found + width; } return count; }",
            "static void frost_text_copy_at(const char *value, long long index, char result[5]) { if (index < 0) { fputs(\"FROST error: Text index is out of range\\n\", stderr); exit(1); } const unsigned char *p = (const unsigned char *)value; long long current = 0; while (*p && current < index) { ++p; while (*p && (*p & 0xC0) == 0x80) ++p; ++current; } if (!*p) { fputs(\"FROST error: Text index is out of range\\n\", stderr); exit(1); } const unsigned char *end = p + 1; while (*end && (*end & 0xC0) == 0x80) ++end; size_t width = (size_t)(end - p); memcpy(result, p, width); result[width] = 0; }",
            "static const char *frost_text_at(const char *value, long long index) { if (index < 0) { fputs(\"FROST error: Text index is out of range\\n\", stderr); exit(1); } const unsigned char *start = (const unsigned char *)value; const unsigned char *p = start; long long current = 0; while (*p && current < index) { ++p; while (*p && (*p & 0xC0) == 0x80) ++p; ++current; } if (!*p) { fputs(\"FROST error: Text index is out of range\\n\", stderr); exit(1); } const unsigned char *end = p + 1; while (*end && (*end & 0xC0) == 0x80) ++end; size_t width = (size_t)(end - p); char *result = frost_text_alloc(width + 1); memcpy(result, p, width); result[width] = 0; return result; }",
            "static void frost_text_cleanup(void) { for (size_t i = 0; i < frost_text_allocation_count; ++i) free(frost_text_allocations[i]); free(frost_text_allocations); frost_text_allocations = NULL; frost_text_allocation_count = frost_text_capacity = 0; }",
            'static void frost_overflow(void) { fputs("FROST error: Int overflow\\n", stderr); exit(1); }',
            'static long long frost_to_int(double value) { if (!isfinite(value) || value >= 9223372036854775808.0 || value < -9223372036854775808.0) { fputs("FROST error: to_int result is outside the signed 64-bit range\\n", stderr); exit(1); } return (long long)value; }',
            'static long long frost_floor(double value) { double result = floor(value); if (!isfinite(result) || result >= 9223372036854775808.0 || result < -9223372036854775808.0) { fputs("FROST error: floor result is outside the signed 64-bit range\\n", stderr); exit(1); } return (long long)result; }',
            'static long long frost_ceil(double value) { double result = ceil(value); if (!isfinite(result) || result >= 9223372036854775808.0 || result < -9223372036854775808.0) { fputs("FROST error: ceil result is outside the signed 64-bit range\\n", stderr); exit(1); } return (long long)result; }',
            'static long long frost_round(double value) { double result = round(value); if (!isfinite(result) || result >= 9223372036854775808.0 || result < -9223372036854775808.0) { fputs("FROST error: round result is outside the signed 64-bit range\\n", stderr); exit(1); } return (long long)result; }',
            'static void frost_assert(bool condition, const char *message) { if (!condition) { fprintf(stderr, "FROST error: %s\\n", message); exit(1); } }',
            "static long long frost_add(long long a, long long b) { if ((b > 0 && a > LLONG_MAX - b) || (b < 0 && a < LLONG_MIN - b)) frost_overflow(); return a + b; }",
            "static long long frost_sub(long long a, long long b) { if ((b < 0 && a > LLONG_MAX + b) || (b > 0 && a < LLONG_MIN + b)) frost_overflow(); return a - b; }",
            "static long long frost_mul(long long a, long long b) { if (a > 0) { if ((b > 0 && a > LLONG_MAX / b) || (b < 0 && b < LLONG_MIN / a)) frost_overflow(); } else if (a < 0) { if ((b > 0 && a < LLONG_MIN / b) || (b < 0 && b < LLONG_MAX / a)) frost_overflow(); } return a * b; }",
            "static long long frost_neg(long long a) { if (a == LLONG_MIN) frost_overflow(); return -a; }",
            "static long long frost_abs(long long a) { if (a == LLONG_MIN) frost_overflow(); return a < 0 ? -a : a; }",
            'static double frost_sqrt(double value) { if (value < 0.0) { fputs("FROST error: sqrt requires a non-negative number\\n", stderr); exit(1); } return sqrt(value); }',
            'static long long frost_sign_i(long long value) { return (value > 0) - (value < 0); }',
            'static long long frost_sign_f(double value) { if (isnan(value)) { fputs("FROST error: sign does not accept NaN\\n", stderr); exit(1); } return (value > 0.0) - (value < 0.0); }',
            "static double frost_abs_f(double a) { return a == 0.0 ? 0.0 : (a < 0.0 ? -a : a); }",
            "static long long frost_min_i(long long a, long long b) { return a <= b ? a : b; }",
            "static long long frost_max_i(long long a, long long b) { return a >= b ? a : b; }",
            "static double frost_min_f(double a, double b) { return a <= b ? a : b; }",
            "static double frost_max_f(double a, double b) { return a >= b ? a : b; }",
            "static double frost_lerp_f(double start, double end, double amount) { return start + (end - start) * amount; }",
            'static void frost_bad_clamp(void) { fputs("FROST error: clamp lower bound exceeds upper bound\\n", stderr); exit(1); }',
            "static long long frost_clamp_i(long long value, long long lower, long long upper) { if (lower > upper) frost_bad_clamp(); return value < lower ? lower : (value > upper ? upper : value); }",
            "static double frost_clamp_f(double value, double lower, double upper) { if (lower > upper) frost_bad_clamp(); return value < lower ? lower : (value > upper ? upper : value); }",
            "static long long frost_range_advance(long long value, long long step) { if (step > 0 && value > LLONG_MAX - step) return LLONG_MAX; if (step < 0 && value < LLONG_MIN - step) return LLONG_MIN; return value + step; }",
            "static double frost_div(double left, double right) {",
            '    if (right == 0.0) { fputs("FROST error: division by zero\\n", stderr); exit(1); }',
            "    return left / right;", "}", "", *declarations, "", *prototypes, "", *definitions, "",
            "int main(void) {", *main_lines, "    frost_text_cleanup();", "    return 0;", "}", "",
        ])


def generate_c(source: str) -> str:
    from .frost import FrostError

    try:
        from .frost import Parser, lex

        statements = Parser(lex(source)).parse()
        static_check(statements)
        program = optimize_ir(lower(statements))
        return IRGenerator(program).generate()
    except StaticTypeError as error:
        raise FrostError(str(error)) from error
