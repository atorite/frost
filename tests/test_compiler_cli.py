import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from prototype.compiler import emit_c_file


class FrostCEmissionTests(unittest.TestCase):
    def test_emits_c_without_a_c_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "hello.frost"
            output = root / "generated" / "hello.c"
            source.write_text("let answer: Int = 40 + 2\nprint(answer)\n", encoding="utf-8")

            result = emit_c_file(source, output)

            self.assertEqual(result, output)
            generated = output.read_text(encoding="utf-8")
            self.assertIn("int main(void)", generated)
            self.assertIn("printf", generated)

    def test_defaults_output_to_c_extension(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)\n", encoding="utf-8")

            result = emit_c_file(source)

            self.assertEqual(result, source.with_suffix(".c"))
            self.assertTrue(result.is_file())

    def test_cli_emit_c_does_not_require_native_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            output = root / "program.c"
            source.write_text("print(42)\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--emit-c", "-o", str(output)],
                capture_output=True,
                text=True,
                check=True,
            )

            self.assertIn("Generated", result.stdout)
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
