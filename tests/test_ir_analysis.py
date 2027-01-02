import unittest

from prototype.ir import IRExpr, IRFunction, IRParameter, IRProgram, IRStmt, parse_to_ir
from prototype.ir_optimizer import optimize
from prototype.ir_analysis import analyze, call_graph


class IRAnalysisTests(unittest.TestCase):
    def test_reports_nested_expression_and_statement_metrics(self):
        program = parse_to_ir(
            "fn add(a: Int, b: Int) -> Int { return a + b }\n"
            "let answer: Int = add(20, 22)\n"
            "if answer == 42 { print(answer) }\n"
        )
        metrics = analyze(program)
        self.assertEqual(metrics.function_count, 1)
        self.assertGreaterEqual(metrics.statement_count, 4)
        self.assertGreaterEqual(metrics.expression_count, 7)
        self.assertGreaterEqual(metrics.maximum_expression_depth, 2)
        self.assertIn(("call", 1), metrics.expression_ops)
        self.assertIn(("if", 1), metrics.statement_ops)

    def test_builds_direct_call_graph_with_nested_calls(self):
        program = parse_to_ir(
            "fn leaf() -> Int { return 1 }\n"
            "fn branch() -> Int { return leaf() }\n"
            "fn root() -> Int { if true { return branch() } else { return leaf() } }\n"
        )
        graph = call_graph(program).as_dict()
        self.assertEqual(graph["leaf"], ())
        self.assertEqual(graph["branch"], ("leaf",))
        self.assertEqual(graph["root"], ("branch", "leaf"))

    def test_detects_direct_and_mutual_recursion_deterministically(self):
        program = parse_to_ir(
            "fn self_call() -> Int { return self_call() }\n"
            "fn alpha() -> Int { return beta() }\n"
            "fn beta() -> Int { return alpha() }\n"
            "fn leaf() -> Int { return 1 }\n"
        )
        graph = call_graph(program)
        self.assertEqual(
            graph.recursive_components(),
            (("alpha", "beta"), ("self_call",)),
        )

    def test_recursive_component_analysis_handles_deep_graphs(self):
        from prototype.ir_analysis import CallGraph

        size = 1500
        graph = CallGraph(tuple(
            (f"fn_{index:04d}", (f"fn_{index + 1:04d}",) if index + 1 < size else ())
            for index in range(size)
        ))
        self.assertEqual(graph.recursive_components(), ())

    def test_recursive_component_analysis_finds_deep_cycle(self):
        from prototype.ir_analysis import CallGraph

        size = 1500
        edges = tuple(
            (f"fn_{index:04d}", (f"fn_{(index + 1) % size:04d}",))
            for index in range(size)
        )
        graph = CallGraph(edges)
        components = graph.recursive_components()
        self.assertEqual(len(components), 1)
        self.assertEqual(len(components[0]), size)

    def test_ignores_non_function_calls_when_finding_recursion(self):
        program = parse_to_ir(
            "fn size(values: List<Int>) -> Int { return len(values) }\n"
        )
        self.assertEqual(call_graph(program).recursive_components(), ())

    def test_does_not_count_calls_in_another_function_as_callers(self):
        program = parse_to_ir(
            "fn first() -> Int { return second() }\n"
            "fn second() -> Int { return 2 }\n"
        )
        graph = call_graph(program).as_dict()
        self.assertEqual(graph, {"first": ("second",), "second": ()})

    def test_analysis_handles_expression_trees_deeper_than_python_recursion(self):
        expression = IRExpr("constant", value=1)
        for _ in range(2500):
            expression = IRExpr("unary", (expression,), value="-")
        program = IRProgram((IRStmt("evaluate", (expression,)),))

        metrics = analyze(program)

        self.assertEqual(metrics.expression_count, 2501)
        self.assertEqual(metrics.maximum_expression_depth, 2501)

    def test_analysis_and_call_graph_handle_deeply_nested_statement_blocks(self):
        statement = IRStmt("return", (IRExpr("call", value="leaf"),))
        for _ in range(1800):
            statement = IRStmt("if", (IRExpr("constant", value=True), (statement,), ()))
        function = IRFunction("caller", (), "Int", (statement,))
        program = IRProgram((IRStmt("function", (function,)),))

        metrics = analyze(program)
        graph = call_graph(program).as_dict()

        self.assertEqual(metrics.statement_count, 1802)
        self.assertEqual(metrics.function_count, 1)
        self.assertEqual(graph, {"caller": ("leaf",)})

    def test_analyzes_optimized_constant_branch_blocks(self):
        program = optimize(parse_to_ir(
            "fn helper() -> Int { return 42 }\n"
            "fn main() -> Int { if true { print(helper()) } else { print(0) }\n return helper() }\n"
        ))

        metrics = analyze(program)
        graph = call_graph(program).as_dict()

        self.assertEqual(metrics.function_count, 2)
        self.assertEqual(dict(metrics.statement_ops)["block"], 1)
        self.assertEqual(graph["main"], ("helper",))
        self.assertEqual(graph["helper"], ())

    def test_call_graph_handles_deep_expression_trees(self):
        expression = IRExpr("call", value="target")
        for _ in range(2500):
            expression = IRExpr("unary", (expression,), value="-")
        function = IRFunction("caller", (), "Int", (IRStmt("return", (expression,)),))
        program = IRProgram((IRStmt("function", (function,)),))

        graph = call_graph(program).as_dict()

        self.assertEqual(graph, {"caller": ("target",)})


if __name__ == "__main__":
    unittest.main()
