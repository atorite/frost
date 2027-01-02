import unittest

from prototype.ir import IRExpr, IRFunction, IRProgram, IRStmt, lower_expression, lower_statement, parse_to_ir
from prototype.typecheck import StaticTypeError


class IntermediateRepresentationTests(unittest.TestCase):
    def test_lowering_handles_expression_trees_deeper_than_python_recursion(self):
        node = ("literal", 1)
        for _ in range(3000):
            node = ("unary", "-", node)

        lowered = lower_expression(node)

        depth = 0
        while lowered.op == "unary":
            depth += 1
            lowered = lowered.args[0]
        self.assertEqual(depth, 3000)
        self.assertEqual(lowered.op, "constant")
        self.assertEqual(lowered.value, 1)

    def test_statement_lowering_handles_deeply_nested_blocks(self):
        node = ("return", ("literal", 9))
        for _ in range(1800):
            node = ("if", ("literal", True), (node,), ())

        lowered = lower_statement(node)

        depth = 0
        while lowered.op == "if":
            depth += 1
            lowered = lowered.args[1][0]
        self.assertEqual(depth, 1800)
        self.assertEqual(lowered.op, "return")
        self.assertEqual(lowered.args[0].value, 9)

    def test_lowers_arithmetic_and_print(self):
        program = parse_to_ir("let answer: Int = 20 + 22\nprint(answer)")
        self.assertIsInstance(program, IRProgram)
        declaration, output = program.statements
        self.assertEqual(declaration.op, "declare")
        self.assertEqual(declaration.args[1].op, "binary")
        self.assertEqual(declaration.args[1].value, "+")
        self.assertEqual(output.op, "print")
        self.assertEqual(output.args[0][0].op, "load")
        self.assertEqual(output.args[0][0].value, "answer")
        self.assertIsNotNone(output.span)

    def test_lowers_multiple_print_values(self):
        program = parse_to_ir('print("score", 42, true)')
        output = program.statements[0]
        self.assertEqual(output.op, "print")
        self.assertEqual([item.op for item in output.args[0]], ["constant", "constant", "constant"])
        self.assertEqual(output.args[0][1].value, 42)

    def test_lowers_functions_and_typed_parameters(self):
        program = parse_to_ir(
            "fn add(a: Int, b: Int) -> Int {\n"
            "  return a + b\n"
            "}\n"
        )
        function = program.statements[0].args[0]
        self.assertIsInstance(function, IRFunction)
        self.assertEqual(function.name, "add")
        self.assertEqual(function.parameters[0].name, "a")
        self.assertEqual(function.parameters[0].type_name, "Int")
        self.assertEqual(function.body[0].op, "return")
        self.assertIsNotNone(program.statements[0].span)
        self.assertIsNotNone(function.body[0].span)
        self.assertIsNotNone(function.body[0].args[0].span)

    def test_lowers_nested_control_flow_and_loop_control(self):
        program = parse_to_ir(
            "let x = 0\n"
            "while x < 3 {\n"
            "  if x == 1 { break }\n"
            "  set x = x + 1\n"
            "}\n"
        )
        loop = program.statements[1]
        self.assertEqual(loop.op, "while")
        branch = loop.args[1][0]
        self.assertEqual(branch.op, "if")
        self.assertEqual(branch.args[1][0].op, "break")
        self.assertEqual(loop.args[1][1].op, "assign")
        self.assertIsNotNone(loop.span)
        self.assertIsNotNone(branch.span)
        self.assertIsNotNone(loop.args[1][0].args[1][0].span)
        self.assertIsNotNone(loop.args[1][1].span)

    def test_lowers_lists_calls_and_indexing(self):
        program = parse_to_ir(
            "fn identity(value: Int) -> Int { return value }\n"
            "let values = [4, 5]\n"
            "print(identity(values[0]))\n"
        )
        self.assertEqual(program.statements[1].args[1].op, "list")
        call = program.statements[2].args[0][0]
        self.assertEqual(call.op, "call")
        self.assertEqual(call.value, "identity")
        self.assertEqual(call.args[0].op, "index")

    def test_lowers_range_iteration(self):
        program = parse_to_ir(
            "for index in range(3) {\n"
            "  print(index)\n"
            "}\n"
        )
        loop = program.statements[0]
        self.assertEqual(loop.op, "for_each")
        self.assertEqual(loop.args[0], "index")
        self.assertEqual(loop.args[1].op, "call")
        self.assertEqual(loop.args[1].value, "range")
        self.assertIsNotNone(loop.span)
        self.assertIsNotNone(loop.args[1].span)
        self.assertIsNotNone(loop.args[2][0].span)

    def test_source_spans_survive_lowering_for_statements_and_nested_expressions(self):
        source = "let answer: Int = 20 + 22\nprint(answer)"
        program = parse_to_ir(source)
        declaration, output = program.statements
        self.assertEqual(
            (declaration.span.start, declaration.span.end, declaration.span.line, declaration.span.column),
            (0, 25, 1, 1),
        )
        expression = declaration.args[1]
        self.assertEqual(expression.span.start, source.index("20"))
        self.assertEqual(expression.span.end, source.index("\n"))
        self.assertEqual((expression.span.line, expression.span.column), (1, 19))
        self.assertEqual(
            (output.span.start, output.span.end, output.span.line, output.span.column),
            (26, len(source), 2, 1),
        )
        self.assertEqual(output.args[0][0].span.start, source.rindex("answer"))

    def test_static_type_error_points_to_the_invalid_expression(self):
        source = "print(1 + \"wrong\")"
        with self.assertRaises(StaticTypeError) as raised:
            parse_to_ir(source)
        message = str(raised.exception)
        self.assertIn("<source>:1:7:", message)
        self.assertIn("Operator '+' requires two numbers or two text values", message)
        self.assertIn("1 | print(1 + \"wrong\")", message)
        self.assertIn("^", message)

    def test_declaration_type_error_points_to_initializer(self):
        source = "let count: Int = \"many\""
        with self.assertRaises(StaticTypeError) as raised:
            parse_to_ir(source)
        self.assertIn("<source>:1:18:", str(raised.exception))
        self.assertIn("declared Int but initialized with Text", str(raised.exception))

    def test_condition_type_error_points_to_condition(self):
        source = "if 42 { print(1) }"
        with self.assertRaises(StaticTypeError) as raised:
            parse_to_ir(source)
        self.assertIn("<source>:1:4:", str(raised.exception))
        self.assertIn("if condition must be a boolean", str(raised.exception))

    def test_rejects_invalid_program_before_lowering(self):
        with self.assertRaises(StaticTypeError):
            parse_to_ir("let value: Int = true\n")


if __name__ == "__main__":
    unittest.main()
