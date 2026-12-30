import unittest

from prototype.frost import Parser, lex, run
from prototype.optimizer import optimize


class FrostOptimizerTests(unittest.TestCase):
    def parse(self, source):
        return Parser(lex(source)).parse()

    def test_constant_arithmetic_is_folded(self):
        optimized = optimize(self.parse("print(2 + 3 * 4)"))
        self.assertEqual(optimized[0], ("print", ("literal", 14)))

    def test_constant_boolean_short_circuit_is_folded(self):
        optimized = optimize(self.parse("print(false and missing())"))
        self.assertEqual(optimized[0], ("print", ("literal", False)))

    def test_numeric_equality_fold_matches_runtime(self):
        optimized = optimize(self.parse("print(1 == 1.0)"))
        self.assertEqual(optimized[0], ("print", ("literal", True)))

    def test_constant_if_selects_only_live_branch(self):
        optimized = optimize(self.parse('if true { print("live") } else { print("dead") }'))
        self.assertEqual(
            optimized,
            [("if", ("literal", True), (("print", ("literal", "live")),), ())],
        )

    def test_constant_false_while_is_removed(self):
        optimized = optimize(self.parse("while false { print(1) }\nprint(2)"))
        self.assertEqual(optimized, [("print", ("literal", 2))])

    def test_division_by_zero_is_not_folded_away(self):
        optimized = optimize(self.parse("print(1 / 0)"))
        self.assertEqual(optimized[0][1][0], "binary")
        with self.assertRaisesRegex(Exception, "Invalid operation"):
            run("print(1 / 0)")

    def test_optimizer_does_not_mutate_input(self):
        original = self.parse("print(3 * 4)")
        optimize(original)
        self.assertEqual(original[0][1][0], "binary")


if __name__ == "__main__":
    unittest.main()
