import unittest

from prototype.ir import parse_to_ir
from prototype.ir_format import format_ir
from prototype.ir_optimizer import optimize


class IRFormattingTests(unittest.TestCase):
    def test_formats_empty_and_multi_value_prints(self):
        program = parse_to_ir('print()\nprint("ready", 42,)')
        self.assertEqual(
            format_ir(program),
            "FROST IR\n  print\n  print constant('ready'), constant(42)",
        )

    def test_formats_optimized_constant_branch_blocks(self):
        program = optimize(parse_to_ir("if true { print(40 + 2) } else { print(0) }"))
        self.assertEqual(format_ir(program), "FROST IR\n  print constant(42)")


    def test_formats_expression_trees_deeper_than_python_recursion(self):
        from prototype.ir import IRExpr, IRProgram, IRStmt

        expression = IRExpr("constant", value=1)
        for _ in range(2500):
            expression = IRExpr("unary", (expression,), value="-")
        program = IRProgram((IRStmt("evaluate", (expression,)),))

        output = format_ir(program)

        self.assertTrue(output.startswith("FROST IR\\n  evaluate unary("))
        self.assertIn("constant(1)", output)
        self.assertEqual(output.count("unary("), 2500)

    def test_formats_deeply_nested_statement_blocks_without_recursion(self):
        from prototype.ir import IRFunction, IRProgram, IRStmt

        statement = IRStmt("return", (IRExpr("constant", value=1),))
        for _ in range(1800):
            statement = IRStmt("if", (IRExpr("constant", value=True), (statement,), ()))
        function = IRFunction("deep", (), "Int", (statement,))
        program = IRProgram((IRStmt("function", (function,)),))

        output = format_ir(program)

        self.assertTrue(output.startswith("FROST IR\\n  function deep() -> Int"))
        self.assertEqual(output.count("if constant(True)"), 1800)
        self.assertEqual(output.count("end"), 1801)

    def test_formats_nested_program_deterministically(self):
        program = parse_to_ir(
            "fn add(a: Int, b: Int) -> Int { return a + b }\n"
            "let result: Int = add(20, 22)\n"
            "if result == 42 { print(result) } else { print(0) }\n"
        )

        expected = (
            "FROST IR\n"
            "  function add(a: Int, b: Int) -> Int\n"
            "    return binary('+', load(a), load(b))\n"
            "  end\n"
            "  declare result: Int = call(add(constant(20), constant(22)))\n"
            "  if binary('==', load(result), constant(42))\n"
            "    print load(result)\n"
            "  else\n"
            "    print constant(0)\n"
            "  end"
        )
        self.assertEqual(format_ir(program), expected)
        self.assertEqual(format_ir(program), format_ir(program))


if __name__ == "__main__":
    unittest.main()
