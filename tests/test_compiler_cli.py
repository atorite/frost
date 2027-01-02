import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from prototype.compiler import compile_file, emit_c_file
from prototype.frost import FrostError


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

    def test_emission_refuses_to_overwrite_the_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            original = "print(42)\n"
            source.write_text(original, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "different from the FROST source path"):
                emit_c_file(source, source)

            self.assertEqual(source.read_text(encoding="utf-8"), original)

    def test_compile_refuses_to_overwrite_the_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            original = "print(42)\n"
            source.write_text(original, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "different from the FROST source path"):
                compile_file(source, source)

            self.assertEqual(source.read_text(encoding="utf-8"), original)

    def test_failed_native_build_preserves_previous_executable(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            output = root / "program"
            source.write_text("print(42)\n", encoding="utf-8")
            output.write_text("previous build", encoding="utf-8")
            failed = subprocess.CompletedProcess(
                args=["fake-compiler"], returncode=1, stdout="",
                stderr="intentional compiler failure",
            )

            with patch("prototype.compiler.subprocess.run", return_value=failed):
                with self.assertRaisesRegex(RuntimeError, "intentional compiler failure"):
                    compile_file(source, output, compiler="fake-compiler")

            self.assertEqual(output.read_text(encoding="utf-8"), "previous build")

    def test_compiler_success_without_executable_preserves_previous_output(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            output = root / "program"
            source.write_text("print(42)\n", encoding="utf-8")
            output.write_text("previous build", encoding="utf-8")
            successful_but_empty = subprocess.CompletedProcess(
                args=["fake-compiler"], returncode=0, stdout="", stderr="",
            )

            with patch("prototype.compiler.subprocess.run", return_value=successful_but_empty):
                with self.assertRaisesRegex(RuntimeError, "did not create the expected executable"):
                    compile_file(source, output, compiler="fake-compiler")

            self.assertEqual(output.read_text(encoding="utf-8"), "previous build")

    def test_failed_c_generation_preserves_previous_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "broken.frost"
            output = root / "generated.c"
            source.write_text("let broken =\n", encoding="utf-8")
            output.write_text("previous C output", encoding="utf-8")

            with self.assertRaises(FrostError):
                emit_c_file(source, output)

            self.assertEqual(output.read_text(encoding="utf-8"), "previous C output")

    def test_defaults_output_to_c_extension(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)\n", encoding="utf-8")

            result = emit_c_file(source)

            self.assertEqual(result, source.with_suffix(".c"))
            self.assertTrue(result.is_file())

    def test_cli_reports_source_output_collision_without_traceback(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            original = "print(42)\n"
            source.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable, "-m", "prototype.compiler", str(source),
                    "--emit-c", "-o", str(source),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("output path must be different", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual(source.read_text(encoding="utf-8"), original)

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

    def test_cli_check_validates_source_without_native_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "valid.frost"
            source.write_text(
                "fn add(a: Int, b: Int) -> Int { return a + b }\n"
                "print(add(20, 22))\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("FROST source check passed", result.stdout)
            self.assertEqual(result.stderr, "")

    def test_cli_check_native_accepts_supported_program_without_c_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "native.frost"
            source.write_text(
                "fn add(a: Int, b: Int) -> Int { return a + b }\n"
                "print(add(20, 22))\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check-native"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("FROST native backend check passed", result.stdout)
            self.assertEqual(result.stderr, "")

    def test_cli_check_native_accepts_text_concatenation_cleanly(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "text.frost"
            source.write_text('let first: Text = "hello"\\nprint(first + " world")\\n', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check-native"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0)
            self.assertIn("FROST native backend check passed", result.stdout)
            self.assertEqual(result.stderr, "")

    def test_cli_rejects_output_option_with_check_mode(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)\\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check-native", "-o", str(Path(temporary) / "ignored")],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("build-only options", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_rejects_ir_inspection_with_emit_c(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)\\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--emit-c", "--dump-ir"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("--emit-c cannot be combined", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_rejects_build_tuning_with_native_check(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)\\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check-native", "--native-cpu"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("build-only options", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_rejects_conflicting_check_modes(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check", "--check-native"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("cannot be combined", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_check_reports_static_errors_without_traceback(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "invalid.frost"
            source.write_text("let value: Int = true\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--check"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("FROST compiler error:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_cli_dumps_readable_ir_without_native_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("fn answer() -> Int { return 42 }\nprint(answer())\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--dump-ir"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("FROST IR", result.stdout)
            self.assertIn("function answer() -> Int", result.stdout)
            self.assertIn("return constant(42)", result.stdout)

    def test_cli_dumps_ir_metrics_without_native_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text(
                "fn add(a: Int, b: Int) -> Int { return a + b }\n"
                "print(add(20, 22))\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--dump-ir-stats"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Functions: 1", result.stdout)
            self.assertIn("Expressions:", result.stdout)
            self.assertIn("Maximum expression depth:", result.stdout)

    def test_cli_dumps_direct_call_graph(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text(
                "fn leaf() -> Int { return 1 }\n"
                "fn root() -> Int { return leaf() }\n"
                "fn loop_a() -> Int { return loop_b() }\n"
                "fn loop_b() -> Int { return loop_a() }\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--dump-call-graph"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("leaf -> (no calls)", result.stdout)
            self.assertIn("root -> leaf", result.stdout)
            self.assertIn("Recursive components: (loop_a, loop_b)", result.stdout)

    def test_ir_inspection_reports_static_type_errors_cleanly(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "invalid.frost"
            source.write_text("let value: Int = true\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "prototype.compiler", str(source), "--dump-ir-stats"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("FROST compiler error:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
