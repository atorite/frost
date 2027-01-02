import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from prototype.compiler import compile_file


HAS_C_COMPILER = bool(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"))


@unittest.skipUnless(HAS_C_COMPILER, "C compiler unavailable")
class PortableIntegerArithmeticTests(unittest.TestCase):
    def _run(self, source_text):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            executable = root / "program"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            return subprocess.run([str(executable)], capture_output=True, text=True)

    def test_generated_c_does_not_require_compiler_specific_overflow_builtins(self):
        from prototype.c_backend import generate_c

        generated = generate_c("print(6 * 7)")
        self.assertNotIn("__builtin_", generated)
        self.assertIn("LLONG_MAX / b", generated)
        self.assertIn("LLONG_MIN / b", generated)

    def test_checked_add_subtract_and_multiply_keep_valid_boundaries(self):
        result = self._run(
            "print(9223372036854775806 + 1)\n"
            "print(-9223372036854775807 - 1)\n"
            "print(-3037000499 * 3037000499)\n"
            "print(3037000499 * 3037000499)"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            ["9223372036854775807", "-9223372036854775808",
             "-9223372030926249001", "9223372030926249001"]
        )

    def test_multiplication_handles_exact_signed_boundaries(self):
        result = self._run(
            "print(-9223372036854775808 * 1)\n"
            "print(-9223372036854775808 * 0)\n"
            "print(-4611686018427387904 * 2)\n"
            "print(2 * -4611686018427387904)\n"
            "print(-3037000499 * 3037000499)\n"
            "print(3037000499 * -3037000499)\n"
            "print(-3037000499 * -3037000499)"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "-9223372036854775808",
                "0",
                "-9223372036854775808",
                "-9223372036854775808",
                "-9223372030926249001",
                "-9223372030926249001",
                "9223372030926249001",
            ],
        )

    def test_checked_multiplication_traps_on_overflow(self):
        result = self._run("print(3037000500 * 3037000500)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Int overflow", result.stderr)

    def test_checked_addition_and_subtraction_trap_on_overflow(self):
        programs = (
            "print(9223372036854775807 + 1)",
            "print(-9223372036854775807 - 2)",
        )
        for source in programs:
            with self.subTest(source=source):
                result = self._run(source)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Int overflow", result.stderr)

    def test_negating_minimum_integer_traps_on_overflow(self):
        result = self._run("print(-(-9223372036854775808))")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Int overflow", result.stderr)

    def test_negative_by_negative_multiplication_traps_on_overflow(self):
        result = self._run("print(-4611686018427387904 * -2)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Int overflow", result.stderr)

    def test_native_range_steps_at_signed_integer_boundaries(self):
        result = self._run(
            "for value in range(9223372036854775806, 9223372036854775807, 2) { print(value) }\n"
            "for value in range(-9223372036854775807, -9223372036854775808, -2) { print(value) }\n"
            "for value in range(0, -1, -9223372036854775808) { print(value) }"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            ["9223372036854775806", "-9223372036854775807", "0"],
        )


if __name__ == "__main__":
    unittest.main()
