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
        self.assertEqual(format_ir(program), "FROST IR\\n  print constant(42)")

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
