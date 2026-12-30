import unittest

from prototype.ir import IRExpr, IRFunction, IRProgram, IRStmt, parse_to_ir


class IntermediateRepresentationTests(unittest.TestCase):
    def test_lowers_arithmetic_and_print(self):
        program = parse_to_ir("let answer: Int = 20 + 22\nprint(answer)")
        self.assertIsInstance(program, IRProgram)
        declaration, output = program.statements
        self.assertEqual(declaration.op, "declare")
        self.assertEqual(declaration.args[1].op, "binary")
        self.assertEqual(declaration.args[1].value, "+")
        self.assertEqual(output, IRStmt("print", (IRExpr("load", value="answer"),)))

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

    def test_lowers_lists_calls_and_indexing(self):
        program = parse_to_ir("let values = [4, 5]\nprint(values[0])\n")
        self.assertEqual(program.statements[0].args[1].op, "list")
        index = program.statements[1].args[0]
        self.assertEqual(index.op, "index")
        self.assertEqual(index.args[0].op, "load")

    def test_rejects_invalid_program_before_lowering(self):
        with self.assertRaises(Exception):
            parse_to_ir("let value: Int = true\n")


if __name__ == "__main__":
    unittest.main()
