"""Experimental C11 backend for FROST's explicitly typed numeric subset."""
from __future__ import annotations

from .typecheck import StaticTypeError, check as static_check, infer


class CodegenError(Exception):
    """The current native backend cannot compile a valid FROST construct."""


def c_type(name):
    mapping = {"Int": "long long", "Float": "double", "Bool": "bool", "Unit": "void"}
    if name not in mapping:
        raise CodegenError(f"Native C backend does not yet support type {name}")
    return mapping[name]


class CGenerator:
    def __init__(self, statements):
        self.statements = statements
        self.functions = {}
        self.global_types = {}
        for statement in statements:
            if statement[0] == "function":
                function = statement[1]
                if function.return_type is None or any(t is None for t in function.parameter_types):
                    raise CodegenError(f"Function {function.name!r} needs explicit parameter and return types for native compilation")
                self.functions[function.name] = (function.parameter_types, function.return_type)
        static_check(statements)
        self._collect_globals()

    def _collect_globals(self):
        for statement in self.statements:
            if statement[0] == "let":
                _, name, expression, annotation = statement
                inferred = infer(expression, self.global_types, self.functions)
                self.global_types[name] = annotation or inferred
                c_type(self.global_types[name])

    def expression(self, node, environment):
        kind = node[0]
        if kind == "literal":
            value = node[1]
            if isinstance(value, bool):
                return "true" if value else "false"
            if isinstance(value, int):
                return str(value)
            if isinstance(value, float):
                return repr(value)
            if value is None:
                return "0"
            raise CodegenError("Text literals are not supported by the current native backend")
        if kind == "variable":
            if node[1] not in environment:
                raise CodegenError(f"Unknown variable {node[1]!r}")
            return "f_" + node[1]
        if kind == "unary":
            _, operator, operand = node
            symbol = "!" if operator == "not" else operator
            return f"({symbol}{self.expression(operand, environment)})"
        if kind == "binary":
            _, operator, left, right = node
            left_code = self.expression(left, environment)
            right_code = self.expression(right, environment)
            if operator == "/":
                return f"(((double)({left_code})) / ((double)({right_code})))"
            symbol = {"and": "&&", "or": "||"}.get(operator, operator)
            return f"({left_code} {symbol} {right_code})"
        if kind == "call":
            _, callee, arguments = node
            if callee[0] != "variable" or callee[1] not in self.functions:
                raise CodegenError("Only explicitly typed user functions are supported in native expressions")
            name = "f_fn_" + callee[1]
            args = ", ".join(self.expression(arg, environment) for arg in arguments)
            return f"{name}({args})"
        raise CodegenError(f"Native backend does not support expression node {kind!r}")

    def expression_type(self, node, environment):
        try:
            return infer(node, environment, self.functions)
        except StaticTypeError as error:
            raise CodegenError(str(error)) from error

    def emit_print(self, expression, environment, indent):
        value_type = self.expression_type(expression, environment)
        value = self.expression(expression, environment)
        prefix = " " * indent
        if value_type == "Int":
            return [f'{prefix}printf("%lld\\n", (long long)({value}));']
        if value_type == "Float":
            return [f'{prefix}printf("%g\\n", (double)({value}));']
        if value_type == "Bool":
            return [f'{prefix}printf("%s\\n", ({value}) ? "True" : "False");']
        raise CodegenError(f"Native print does not yet support type {value_type}")

    def emit_block(self, statements, environment, indent=4, top_level=False):
        lines = []
        pad = " " * indent
        for statement in statements:
            kind = statement[0]
            if kind == "function":
                continue
            if kind == "let":
                _, name, expression, annotation = statement
                value_type = annotation or self.expression_type(expression, environment)
                c_type(value_type)
                environment[name] = value_type
                if top_level:
                    lines.append(f"{pad}f_{name} = {self.expression(expression, environment)};")
                else:
                    lines.append(f"{pad}{c_type(value_type)} f_{name} = {self.expression(expression, environment)};")
            elif kind == "set":
                _, name, expression = statement
                if name not in environment:
                    raise CodegenError(f"Unknown variable {name!r}")
                lines.append(f"{pad}f_{name} = {self.expression(expression, environment)};")
            elif kind == "print":
                lines.extend(self.emit_print(statement[1], environment, indent))
            elif kind == "return":
                if statement[1] == ("literal", None):
                    lines.append(f"{pad}return;")
                else:
                    lines.append(f"{pad}return {self.expression(statement[1], environment)};")
            elif kind == "expression":
                lines.append(f"{pad}{self.expression(statement[1], environment)};")
            elif kind == "break":
                lines.append(f"{pad}break;")
            elif kind == "continue":
                lines.append(f"{pad}continue;")
            elif kind == "if":
                _, condition, then_body, else_body = statement
                lines.append(f"{pad}if ({self.expression(condition, environment)}) {{")
                lines.extend(self.emit_block(then_body, dict(environment), indent + 4))
                if else_body:
                    lines.append(f"{pad}}} else {{")
                    lines.extend(self.emit_block(else_body, dict(environment), indent + 4))
                lines.append(f"{pad}}}")
            elif kind == "while":
                _, condition, body = statement
                lines.append(f"{pad}while ({self.expression(condition, environment)}) {{")
                lines.extend(self.emit_block(body, dict(environment), indent + 4))
                lines.append(f"{pad}}}")
            else:
                raise CodegenError(f"Native backend does not yet support statement {kind!r}")
        return lines

    def emit_function(self, function):
        return_type = c_type(function.return_type)
        parameters = ", ".join(
            f"{c_type(parameter_type)} f_{name}"
            for name, parameter_type in zip(function.parameters, function.parameter_types)
        ) or "void"
        environment = dict(self.global_types)
        environment.update(dict(zip(function.parameters, function.parameter_types)))
        lines = [f"{return_type} f_fn_{function.name}({parameters}) {{"]
        lines.extend(self.emit_block(function.body, environment, 4))
        if function.return_type == "Unit":
            lines.append("    return;")
        lines.append("}")
        return "\n".join(lines)

    def generate(self):
        declarations = []
        prototypes = []
        definitions = []
        for name, value_type in self.global_types.items():
            declarations.append(f"{c_type(value_type)} f_{name};")
        for statement in self.statements:
            if statement[0] == "function":
                function = statement[1]
                return_type = c_type(function.return_type)
                parameters = ", ".join(
                    f"{c_type(parameter_type)} f_{name}"
                    for name, parameter_type in zip(function.parameters, function.parameter_types)
                ) or "void"
                prototypes.append(f"{return_type} f_fn_{function.name}({parameters});")
                definitions.append(self.emit_function(function))
        main_env = dict(self.global_types)
        main_lines = self.emit_block(self.statements, main_env, 4, top_level=True)
        return "\n".join([
            "#include <stdbool.h>",
            "#include <stdio.h>",
            "",
            *declarations,
            "",
            *prototypes,
            "",
            *definitions,
            "",
            "int main(void) {",
            *main_lines,
            "    return 0;",
            "}",
            "",
        ])


def generate_c(source: str) -> str:
    from .frost import FrostError, Parser, lex

    statements = Parser(lex(source)).parse()
    try:
        return CGenerator(statements).generate()
    except StaticTypeError as error:
        raise FrostError(str(error)) from error
