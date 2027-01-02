import unittest

from prototype.ir import IRExpr, IRProgram, IRStmt, parse_to_ir
from prototype.ir_optimizer import optimize, optimize_expression


class IntermediateRepresentationOptimizerTests(unittest.TestCase):

    def test_optimizer_handles_expression_trees_deeper_than_python_recursion(self):
        expression = IRExpr("constant", value=1)
        for _ in range(2500):
            expression = IRExpr("unary", (expression,), value="-")

        optimized = optimize_expression(expression)

        self.assertEqual(optimized.op, "constant")
        self.assertEqual(optimized.value, 1)


    def test_optimizer_handles_deeply_nested_statement_blocks(self):
        statement = IRStmt("return", (IRExpr("constant", value=7),))
        for _ in range(1800):
            statement = IRStmt("if", (IRExpr("constant", value=True), (statement,), ()))

        optimized = optimize(IRProgram((statement,)))

        current = optimized.statements[0]
        block_count = 0
        while current.op == "block":
            block_count += 1
            current = current.args[0][0]
        self.assertEqual(block_count, 1800)
        self.assertEqual(current.op, "return")
        self.assertEqual(current.args[0].value, 7)

    def test_folds_arithmetic(self):
        program = parse_to_ir("let answer: Int = (20 + 22) * 2\n")
        optimized = optimize(program)
        expression = optimized.statements[0].args[1]
        self.assertEqual((expression.op, expression.value), ("constant", 84))
        self.assertIsNotNone(expression.span)
        self.assertEqual(expression.span.start, 18)

    def test_folds_boolean_short_circuit_without_touching_right(self):
        program = parse_to_ir("let result = false and (1 / 0 > 2)\n")
        optimized = optimize(program)
        folded = optimized.statements[0].args[1]
        self.assertEqual((folded.op, folded.value), ("constant", False))
        self.assertIsNotNone(folded.span)


    def test_simplifies_boolean_identity_without_changing_short_circuit(self):
        program = parse_to_ir("let first = true and (2 > 1)\nlet second = false or (3 > 2)\n")
        optimized = optimize(program)
        self.assertEqual((optimized.statements[0].args[1].op, optimized.statements[0].args[1].value), ("constant", True))
        self.assertEqual((optimized.statements[1].args[1].op, optimized.statements[1].args[1].value), ("constant", True))
        self.assertIsNotNone(optimized.statements[0].args[1].span)
        self.assertIsNotNone(optimized.statements[1].args[1].span)

    def test_optimizer_keeps_spans_when_it_cannot_fold(self):
        program = parse_to_ir("let value = 1 / 0\n")
        expression = optimize(program).statements[0].args[1]
        self.assertEqual(expression.op, "binary")
        self.assertIsNotNone(expression.span)
        self.assertEqual(expression.span.start, 12)

    def test_preserves_spans_for_unary_and_boolean_identity_fallbacks(self):
        source = "let value: Int = 2\nlet flag: Bool = false\nlet negative = -value\nlet truth = false or flag\n"
        program = parse_to_ir(source)
        optimized = optimize(program)
        unary = optimized.statements[2].args[1]
        boolean = optimized.statements[3].args[1]
        self.assertEqual(unary.op, "unary")
        self.assertIsNotNone(unary.span)
        self.assertEqual(boolean.op, "load")
        self.assertIsNotNone(boolean.span)
        self.assertEqual(boolean.span.start, source.rindex("flag"))

    def test_does_not_fold_division_by_zero(self):
        program = parse_to_ir("let result = 1 / 0\n")
        optimized = optimize(program)
        expression = optimized.statements[0].args[1]
        self.assertEqual(expression.op, "binary")
        self.assertIsNotNone(expression.span)

    def test_simplifies_constant_branch(self):
        program = parse_to_ir("if true { print(1) } else { print(2) }\n")
        optimized = optimize(program)
        expected = IRStmt("block", ((IRStmt("print", (IRExpr("constant", value=1),)),),))
        self.assertEqual(len(optimized.statements), 1)
        self.assertEqual(optimized.statements[0].op, "block")
        self.assertIsNotNone(optimized.statements[0].span)
        self.assertEqual(optimized.statements[0].args[0][0].args[0][0].value, 1)


    def test_optimizes_nested_blocks_recursively(self):
        program = parse_to_ir("if true { if true { print(1 + 2) } }\n")
        optimized = optimize(program)
        outer_block = optimized.statements[0]
        inner_block = outer_block.args[0][0]
        print_statement = inner_block.args[0][0]
        self.assertEqual((print_statement.args[0][0].op, print_statement.args[0][0].value), ("constant", 3))
        self.assertIsNotNone(print_statement.span)
        self.assertIsNotNone(print_statement.args[0][0].span)
        self.assertEqual(optimize(optimized), optimized)

    def test_removes_constant_false_loop(self):
        program = parse_to_ir("while false { print(1) }\n")
        self.assertEqual(optimize(program).statements, ())

    def test_does_not_mutate_input(self):
        program = parse_to_ir("let value = 4 + 5\n")
        optimized = optimize(program)
        self.assertNotEqual(program, optimized)
        self.assertEqual(program.statements[0].args[1].op, "binary")


if __name__ == "__main__":
    unittest.main()
