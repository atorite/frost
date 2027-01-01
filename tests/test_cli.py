import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "prototype" / "frost.py"


class FrostCliTests(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run(
            [sys.executable, str(CLI), *map(str, arguments)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )

    def test_version_flag(self):
        result = self.run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn("FROST 0.8.0-dev", result.stdout)

    def test_native_compiler_version_flag(self):
        result = subprocess.run(
            [sys.executable, "-m", "prototype.compiler", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("FROST compiler 0.8.0-dev", result.stdout)

    @unittest.skipUnless(shutil.which("frost"), "FROST CLI is not installed")
    def test_installed_frost_entry_point(self):
        result = subprocess.run([shutil.which("frost"), "--version"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("FROST 0.8.0-dev", result.stdout)

    @unittest.skipUnless(shutil.which("frostc"), "FROST compiler CLI is not installed")
    def test_installed_frostc_entry_point(self):
        result = subprocess.run([shutil.which("frostc"), "--version"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("FROST compiler 0.8.0-dev", result.stdout)

    def test_check_flag_does_not_execute_program(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "check.frost"
            source.write_text("print(1 / 0)", encoding="utf-8")
            result = self.run_cli("--check", source)
            self.assertEqual(result.returncode, 0)
            self.assertIn("FROST check passed", result.stdout)

    def test_check_flag_reports_static_errors(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "bad.frost"
            source.write_text('let count: Int = "wrong"', encoding="utf-8")
            result = self.run_cli("--check", source)
            self.assertEqual(result.returncode, 1)
            self.assertIn("declared Int", result.stderr)

    def test_default_mode_runs_program(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "run.frost"
            source.write_text("print(6 * 7)", encoding="utf-8")
            result = self.run_cli(source)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.splitlines(), ["42"])

    def test_cli_runs_conversion_example(self):
        result = self.run_cli(ROOT / "examples" / "conversions.frost")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "Score: 87",
                "Ratio: 0.875",
                "Rounded down toward zero: -4",
            ],
        )

    def test_cli_runs_relative_imported_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "math.frost").write_text("fn double(value: Int) -> Int { return value * 2 }\n", encoding="utf-8")
            (root / "main.frost").write_text('import "math"\nprint(double(21))', encoding="utf-8")
            result = self.run_cli(root / "main.frost")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["42"])

    def test_cli_checks_imported_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "math.frost").write_text("fn double(value: Int) -> Int { return value * 2 }\n", encoding="utf-8")
            (root / "main.frost").write_text('import "math"\nprint(double(21))', encoding="utf-8")
            result = self.run_cli("--check", root / "main.frost")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("FROST check passed", result.stdout)

    def test_cli_reports_import_cycles(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "a.frost").write_text('import "b"\n', encoding="utf-8")
            (root / "b.frost").write_text('import "a"\n', encoding="utf-8")
            result = self.run_cli(root / "a.frost")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Import cycle detected", result.stderr)

    def test_cli_rejects_import_inside_function(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "main.frost"
            source.write_text('fn main() {\n  import "math"\n}\n', encoding="utf-8")
            result = self.run_cli(source)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Imports are only allowed at the top level", result.stderr)

    def test_cli_rejects_import_inside_conditional(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "main.frost"
            source.write_text('if true { import "math" }\n', encoding="utf-8")
            result = self.run_cli(source)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Imports are only allowed at the top level", result.stderr)

    def test_cli_reports_missing_imported_module(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "main.frost"
            source.write_text('import "missing"\n', encoding="utf-8")
            result = self.run_cli(source)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Cannot read imported module", result.stderr)

    def test_cli_reports_imported_module_parse_errors_with_filename(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = root / "broken.frost"
            module.write_text("let answer =\n", encoding="utf-8")
            source = root / "main.frost"
            source.write_text('import "broken"\n', encoding="utf-8")
            result = self.run_cli(source)
            self.assertEqual(result.returncode, 1)
            self.assertIn(str(module.resolve()), result.stderr)

    def test_cli_reports_imported_module_type_errors_with_source_location(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = root / "values.frost"
            module.write_text('let count: Int = "wrong"\n', encoding="utf-8")
            source = root / "main.frost"
            source.write_text('import "values"\nprint(1)\n', encoding="utf-8")
            result = self.run_cli("--check", source)
            self.assertEqual(result.returncode, 1)
            self.assertIn(f"{module.resolve()}:1:", result.stderr)
            self.assertIn('let count: Int = "wrong"', result.stderr)
            self.assertIn("^", result.stderr)

    def test_cli_reports_type_errors_in_imported_function_bodies(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = root / "math.frost"
            module.write_text(
                'fn broken() -> Int {\n  return "not an integer"\n}\n',
                encoding="utf-8",
            )
            source = root / "main.frost"
            source.write_text('import "math"\nprint(1)\n', encoding="utf-8")
            result = self.run_cli("--check", source)
            self.assertEqual(result.returncode, 1)
            self.assertIn(f"{module.resolve()}:2:", result.stderr)
            self.assertIn("^", result.stderr)

    def test_cli_reports_lexer_errors_in_imported_modules_with_filename(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = root / "broken.frost"
            module.write_text('print("unterminated)\n', encoding="utf-8")
            source = root / "main.frost"
            source.write_text('import "broken"\n', encoding="utf-8")
            result = self.run_cli(source)
            self.assertEqual(result.returncode, 1)
            self.assertIn(str(module.resolve()), result.stderr)
            self.assertIn("Unexpected character", result.stderr)

    def test_cli_preserves_locations_through_nested_imports(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            leaf = root / "leaf.frost"
            leaf.write_text(
                'fn broken() -> Int {\n  return "wrong"\n}\n',
                encoding="utf-8",
            )
            middle = root / "middle.frost"
            middle.write_text('import "leaf"\n', encoding="utf-8")
            source = root / "main.frost"
            source.write_text('import "middle"\n', encoding="utf-8")
            result = self.run_cli("--check", source)
            self.assertEqual(result.returncode, 1)
            self.assertIn(f"{leaf.resolve()}:2:", result.stderr)
            self.assertIn('return "wrong"', result.stderr)
            self.assertIn("^", result.stderr)

    def test_cli_loads_diamond_import_only_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "common.frost").write_text(
                'print("loaded")\nfn answer() -> Int { return 42 }\n',
                encoding="utf-8",
            )
            (root / "left.frost").write_text('import "common"\n', encoding="utf-8")
            (root / "right.frost").write_text('import "common"\n', encoding="utf-8")
            (root / "main.frost").write_text(
                'import "left"\nimport "right"\nprint(answer())\n',
                encoding="utf-8",
            )
            result = self.run_cli(root / "main.frost")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(), ["loaded", "42"])

    def test_new_command_creates_runnable_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self.run_cli("new", "demo", "--directory", temporary)
            root = Path(temporary) / "demo"
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((root / "main.frost").is_file())
            self.assertTrue((root / "README.md").is_file())
            starter = (root / "main.frost").read_text(encoding="utf-8")
            self.assertIn("def main() {", starter)
            self.assertNotIn("let ", starter)
            self.assertNotIn("set ", starter)
            run_result = self.run_cli(root / "main.frost")
            self.assertEqual(run_result.returncode, 0, run_result.stderr)
            self.assertEqual(run_result.stdout.splitlines(), ["Hello from FROST!"])

    def test_new_command_creates_missing_parent_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / "nested" / "projects"
            result = self.run_cli("new", "demo", "--directory", destination)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((destination / "demo" / "main.frost").is_file())

    def test_new_command_refuses_to_overwrite_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "demo"
            root.mkdir()
            marker = root / "keep.txt"
            marker.write_text("keep", encoding="utf-8")
            result = self.run_cli("new", "demo", "--directory", temporary)
            self.assertEqual(result.returncode, 1)
            self.assertTrue(marker.exists())

    def test_new_command_validates_project_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self.run_cli("new", "../outside", "--directory", temporary)
            self.assertEqual(result.returncode, 1)
            self.assertFalse((Path(temporary).parent / "outside").exists())


if __name__ == "__main__":
    unittest.main()
