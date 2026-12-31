"""Read-only structural analysis for FROST intermediate programs.

These utilities are intended for compiler diagnostics, optimization reports,
and future tooling. They never mutate the immutable IR.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import Counter

from .ir import IRExpr, IRProgram, IRStmt


@dataclass(frozen=True)
class IRMetrics:
    expression_count: int
    statement_count: int
    function_count: int
    maximum_expression_depth: int
    expression_ops: tuple[tuple[str, int], ...]
    statement_ops: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class CallGraph:
    """Function names mapped to sorted, statically visible callees."""
    edges: tuple[tuple[str, tuple[str, ...]], ...]

    def as_dict(self) -> dict[str, tuple[str, ...]]:
        return dict(self.edges)

    def recursive_components(self) -> tuple[tuple[str, ...], ...]:
        """Return mutually recursive function groups, including self-recursion.

        Components and their members are sorted for deterministic reports.
        Calls to built-ins or other non-function names are ignored.
        """
        graph = self.as_dict()
        known = set(graph)
        # Iterative Kosaraju avoids Python recursion limits on large projects.
        visited: set[str] = set()
        finish_order: list[str] = []

        for root in sorted(graph):
            if root in visited:
                continue
            visited.add(root)
            stack: list[tuple[str, int]] = [(root, 0)]
            while stack:
                name, offset = stack[-1]
                neighbors = graph[name]
                while offset < len(neighbors) and (
                    neighbors[offset] not in known or neighbors[offset] in visited
                ):
                    offset += 1
                if offset < len(neighbors):
                    neighbor = neighbors[offset]
                    stack[-1] = (name, offset + 1)
                    visited.add(neighbor)
                    stack.append((neighbor, 0))
                else:
                    finish_order.append(name)
                    stack.pop()

        reverse: dict[str, list[str]] = {name: [] for name in graph}
        for caller, callees in graph.items():
            for callee in callees:
                if callee in known:
                    reverse[callee].append(caller)
        for callers in reverse.values():
            callers.sort()

        assigned: set[str] = set()
        recursive: list[tuple[str, ...]] = []
        for root in reversed(finish_order):
            if root in assigned:
                continue
            component: list[str] = []
            pending = [root]
            assigned.add(root)
            while pending:
                name = pending.pop()
                component.append(name)
                for caller in reverse[name]:
                    if caller not in assigned:
                        assigned.add(caller)
                        pending.append(caller)
            component.sort()
            if len(component) > 1 or root in graph[root]:
                recursive.append(tuple(component))
        return tuple(sorted(recursive))


def _expression_children(expression: IRExpr) -> tuple[IRExpr, ...]:
    return tuple(item for item in expression.args if isinstance(item, IRExpr))


def _statement_expressions(statement: IRStmt) -> tuple[IRExpr, ...]:
    found: list[IRExpr] = []

    def visit(value):
        if isinstance(value, IRExpr):
            found.append(value)
        elif isinstance(value, (tuple, list)):
            for item in value:
                visit(item)

    visit(statement.args)
    return tuple(found)


def analyze(program: IRProgram) -> IRMetrics:
    """Count IR nodes and report the deepest expression tree."""
    expression_ops: Counter[str] = Counter()
    statement_ops: Counter[str] = Counter()
    expression_count = 0
    statement_count = 0
    function_count = 0
    maximum_depth = 0

    def expression(node: IRExpr, depth: int) -> None:
        nonlocal expression_count, maximum_depth
        expression_count += 1
        expression_ops[node.op] += 1
        maximum_depth = max(maximum_depth, depth)
        for child in _expression_children(node):
            expression(child, depth + 1)

    def statements(items: tuple[IRStmt, ...]) -> None:
        nonlocal statement_count, function_count
        for statement in items:
            statement_count += 1
            statement_ops[statement.op] += 1
            if statement.op == "function":
                function_count += 1
                statements(statement.args[0].body)
                continue
            if statement.op == "if":
                expression(statement.args[0], 1)
                statements(statement.args[1])
                statements(statement.args[2])
            elif statement.op == "while":
                expression(statement.args[0], 1)
                statements(statement.args[1])
            elif statement.op == "for_each":
                expression(statement.args[1], 1)
                statements(statement.args[2])
            else:
                for node in _statement_expressions(statement):
                    expression(node, 1)

    statements(program.statements)
    return IRMetrics(
        expression_count,
        statement_count,
        function_count,
        maximum_depth,
        tuple(sorted(expression_ops.items())),
        tuple(sorted(statement_ops.items())),
    )


def call_graph(program: IRProgram) -> CallGraph:
    """Collect direct named calls per function, including nested expressions."""
    functions = {
        statement.args[0].name: statement.args[0]
        for statement in program.statements
        if statement.op == "function"
    }

    def calls_in_expr(expression: IRExpr, output: set[str]) -> None:
        if expression.op == "call":
            output.add(expression.value)
        for child in _expression_children(expression):
            calls_in_expr(child, output)

    def calls_in_statements(items: tuple[IRStmt, ...], output: set[str]) -> None:
        for statement in items:
            if statement.op == "function":
                continue
            if statement.op == "if":
                calls_in_expr(statement.args[0], output)
                calls_in_statements(statement.args[1], output)
                calls_in_statements(statement.args[2], output)
            elif statement.op == "while":
                calls_in_expr(statement.args[0], output)
                calls_in_statements(statement.args[1], output)
            elif statement.op == "for_each":
                calls_in_expr(statement.args[1], output)
                calls_in_statements(statement.args[2], output)
            else:
                for node in _statement_expressions(statement):
                    calls_in_expr(node, output)

    edges = []
    for name, function in sorted(functions.items()):
        callees: set[str] = set()
        calls_in_statements(function.body, callees)
        edges.append((name, tuple(sorted(callees))))
    return CallGraph(tuple(edges))
