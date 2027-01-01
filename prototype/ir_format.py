"""Stable, human-readable formatting for FROST's immutable IR."""

from __future__ import annotations

from .ir import IRExpr, IRFunction, IRProgram, IRStmt


def _expression(node: IRExpr) -> str:
    if node.op == "constant":
        return f"constant({node.value!r})"
    if node.op == "load":
        return f"load({node.value})"
    if node.op == "call":
        arguments = ", ".join(_expression(item) for item in node.args)
        return f"call({node.value}({arguments}))"
    if node.op == "unary":
        return f"unary({node.value!r}, {_expression(node.args[0])})"
    if node.op == "binary":
        left, right = node.args
        return f"binary({node.value!r}, {_expression(left)}, {_expression(right)})"
    if node.op == "list":
        return "list(" + ", ".join(_expression(item) for item in node.args) + ")"
    if node.op == "index":
        target, index = node.args
        return f"index({_expression(target)}, {_expression(index)})"
    raise ValueError(f"Unknown FROST IR expression operation: {node.op!r}")


def _block(statements: tuple[IRStmt, ...], depth: int) -> list[str]:
    lines: list[str] = []
    pad = "  " * depth
    for statement in statements:
        op, args = statement.op, statement.args
        if op == "declare":
            name, value, annotation = args
            suffix = f": {annotation}" if annotation else ""
            lines.append(f"{pad}declare {name}{suffix} = {_expression(value)}")
        elif op == "assign":
            lines.append(f"{pad}assign {args[0]} = {_expression(args[1])}")
        elif op == "print":
            values = ", ".join(_expression(item) for item in args[0])
            lines.append(f"{pad}print" + (f" {values}" if values else ""))
        elif op in ("return", "evaluate"):
            label = {"return": "return", "evaluate": "evaluate"}[op]
            lines.append(f"{pad}{label} {_expression(args[0])}")
        elif op == "block":
            lines.extend(_block(args[0], depth))
        elif op == "if":
            condition, then_body, else_body = args
            lines.append(f"{pad}if {_expression(condition)}")
            lines.extend(_block(then_body, depth + 1))
            if else_body:
                lines.append(f"{pad}else")
                lines.extend(_block(else_body, depth + 1))
            lines.append(f"{pad}end")
        elif op == "while":
            condition, body = args
            lines.append(f"{pad}while {_expression(condition)}")
            lines.extend(_block(body, depth + 1))
            lines.append(f"{pad}end")
        elif op == "for_each":
            name, iterable, body = args
            lines.append(f"{pad}for {name} in {_expression(iterable)}")
            lines.extend(_block(body, depth + 1))
            lines.append(f"{pad}end")
        elif op == "function":
            function = args[0]
            parameters = ", ".join(
                f"{item.name}: {item.type_name}" if item.type_name else item.name
                for item in function.parameters
            )
            result = f" -> {function.return_type}" if function.return_type else ""
            lines.append(f"{pad}function {function.name}({parameters}){result}")
            lines.extend(_block(function.body, depth + 1))
            lines.append(f"{pad}end")
        elif op in ("break", "continue"):
            lines.append(f"{pad}{op}")
        else:
            raise ValueError(f"Unknown FROST IR statement operation: {op!r}")
    return lines


def format_ir(program: IRProgram) -> str:
    """Return a deterministic, source-like tree view of an IR program."""
    return "\n".join(["FROST IR", *_block(program.statements, 1)])
