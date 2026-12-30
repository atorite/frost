import unittest

from prototype.frost import FrostError, run


class FrostPrototypeTests(unittest.TestCase):
    def test_variables_and_arithmetic(self):
        source = "let answer = (6 * 7) + 1\nprint(answer)\n"
        self.assertEqual(run(source), ["43"])

    def test_text(self):
        self.assertEqual(run('let word = "hello"\nprint(word)\n'), ["hello"])

    def test_operator_precedence(self):
        self.assertEqual(run("print(2 + 3 * 4)\n"), ["14"])

    def test_semicolon_separators(self):
        self.assertEqual(run("let x = 4; let y = x + 3; print(y)"), ["7"])

    def test_comments_and_blank_lines(self):
        source = "# first line\n\nlet value = 9 # inline comment\nprint(value)"
        self.assertEqual(run(source), ["9"])

    def test_unary_minus_and_parentheses(self):
        self.assertEqual(run("print(-(2 + 3) * -4)"), ["20"])

    def test_unary_plus(self):
        self.assertEqual(run("print(+12)"), ["12"])

    def test_decimal_arithmetic(self):
        self.assertEqual(run("print(1.5 + 2.25)"), ["3.75"])

    def test_unknown_variable(self):
        with self.assertRaises(FrostError):
            run("print(missing)\n")

    def test_duplicate_variable(self):
        with self.assertRaises(FrostError):
            run("let x = 1\nlet x = 2\n")

    def test_division_by_zero(self):
        with self.assertRaisesRegex(FrostError, "Invalid operation"):
            run("print(1 / 0)")

    def test_unary_operator_rejects_text(self):
        with self.assertRaisesRegex(FrostError, "requires a number"):
            run('print(-"cold")')

    def test_unexpected_character(self):
        with self.assertRaisesRegex(FrostError, "Unexpected character"):
            run("print(1 @ 2)")


if __name__ == "__main__":
    unittest.main()
