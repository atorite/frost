"""Stable, human-readable formatting for FROST's immutable IR."""

from __future__ import annotations

from .ir import IRExpr, IRProgram, IRStmt


def _expression(node: IRExpr) -> str:
    """Format an expression tree without depending on Python's recursion limit."""
    rendered: dict[int, str] = {}
    pending: list[tuple[IRExpr, bool]] = [(node, False)]

    while pending:
        current, expanded = pending.pop()
        children = tuple(item for item in current.args if isinstance(item, IRExpr))
        if not expanded:
            pending.append((current, True))
            pending.extend((child, False) for child in reversed(children))
            continue

        values = [rendered[id(child)] for child in children]
        op = current.op
        if op == "constant":
            result = f"constant({current.value!r})"
        elif op == "load":
            result = f"load({current.value})"
        elif op == "call":
            result = f"call({current.value}({', '.join(values)}))"
        elif op == "unary":
            result = f"unary({current.value!r}, {values[0]})"
        elif op == "binary":
            result = f"binary({current.value!r}, {values[0]}, {values[1]})"
        elif op == "list":
            result = "list(" + ", ".join(values) + ")"
        elif op == "index":
            result = f"index({values[0]}, {values[1]})"
        else:
            raise ValueError(f"Unknown FROST IR expression operation: {op!r}")
        rendered[id(current)] = result

    return rendered[id(node)]


def _block(statements: tuple[IRStmt, ...], depth: int) -> list[str]:
    """Format nested statement blocks with an explicit work stack."""
    lines: list[str] = []
    pending: list[tuple[str, object, int]] = [
        ("statement", statement, depth) for statement in reversed(statements)
    ]

    while pending:
        kind, value, current_depth = pending.pop()
        if kind == "line":
            lines.append(value)  # type: ignore[arg-type]
            continue
        if kind == "block":
            block = value
            pending.extend(
                ("statement", statement, current_depth)
                for statement in reversed(block)  # type: ignore[arg-type]
            )
            continue

        statement = value
        op, args = statement.op, statement.args  # type: ignore[union-attr]
        pad = "  " * current_depth
        if op == "declare":
            name, expression, annotation = args
            suffix = f": {annotation}" if annotation else ""
            lines.append(f"{pad}declare {name}{suffix} = {_expression(expression)}")
        elif op == "assign":
            lines.append(f"{pad}assign {args[0]} = {_expression(args[1])}")
        elif op == "print":
            values = ", ".join(_expression(item) for item in args[0])
            lines.append(f"{pad}print" + (f" {values}" if values else ""))
        elif op in ("return", "evaluate"):
            lines.append(f"{pad}{op} {_expression(args[0])}")
        elif op == "block":
            pending.append(("block", args[0], current_depth))
        elif op == "if":
            condition, then_body, else_body = args
            pending.append(("line", f"{pad}end", current_depth))
            if else_body:
                pending.append(("block", else_body, current_depth + 1))
                pending.append(("line", f"{pad}else", current_depth))
            pending.append(("block", then_body, current_depth + 1))
            pending.append(("line", f"{pad}if {_expression(condition)}", current_depth))
        elif op == "while":
            condition, body = args
            pending.append(("line", f"{pad}end", current_depth))
            pending.append(("block", body, current_depth + 1))
            pending.append(("line", f"{pad}while {_expression(condition)}", current_depth))
        elif op == "for_each":
            name, iterable, body = args
            pending.append(("line", f"{pad}end", current_depth))
            pending.append(("block", body, current_depth + 1))
            pending.append(("line", f"{pad}for {name} in {_expression(iterable)}", current_depth))
        elif op == "function":
            function = args[0]
            parameters = ", ".join(
                f"{item.name}: {item.type_name}" if item.type_name else item.name
                for item in function.parameters
            )
            result = f" -> {function.return_type}" if function.return_type else ""
            pending.append(("line", f"{pad}end", current_depth))
            pending.append(("block", function.body, current_depth + 1))
            pending.append(("line", f"{pad}function {function.name}({parameters}){result}", current_depth))
        elif op in ("break", "continue"):
            lines.append(f"{pad}{op}")
        else:
            raise ValueError(f"Unknown FROST IR statement operation: {op!r}")

    return lines


def format_ir(program: IRProgram) -> str:
    """Return a deterministic, source-like tree view of an IR program."""
    return "\n".join(["FROST IR", *_block(program.statements, 1)])
