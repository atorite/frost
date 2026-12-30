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

    def test_unknown_variable(self):
        with self.assertRaises(FrostError):
            run("print(missing)\n")

    def test_duplicate_variable(self):
        with self.assertRaises(FrostError):
            run("let x = 1\nlet x = 2\n")


if __name__ == "__main__":
    unittest.main()
