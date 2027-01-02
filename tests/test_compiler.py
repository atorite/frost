import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from prototype.c_backend import CodegenError, generate_c
from prototype.compiler import compile_file, main
from prototype.frost import FrostError, run


class FrostCompilerCliTests(unittest.TestCase):
    def test_check_native_succeeds_without_invoking_a_c_compiler(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "supported.frost"
            source.write_text("print(42)", encoding="utf-8")
            output = io.StringIO()
            with patch.object(sys, "argv", ["frostc", str(source), "--check-native"]):
                with contextlib.redirect_stdout(output):
                    self.assertEqual(main(), 0)
            self.assertIn("FROST native backend check passed", output.getvalue())

    def test_check_native_reports_unsupported_features(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "unsupported.frost"
            source.write_text("print([1, 2])", encoding="utf-8")
            errors = io.StringIO()
            with patch.object(sys, "argv", ["frostc", str(source), "--check-native"]):
                with contextlib.redirect_stderr(errors):
                    with self.assertRaises(SystemExit) as raised:
                        main()
            self.assertEqual(raised.exception.code, 1)
            self.assertIn("Native List values are not supported yet", errors.getvalue())

    def test_check_modes_cannot_be_combined(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)", encoding="utf-8")
            errors = io.StringIO()
            with patch.object(sys, "argv", ["frostc", str(source), "--check", "--check-native"]):
                with contextlib.redirect_stderr(errors):
                    with self.assertRaises(SystemExit) as raised:
                        main()
            self.assertEqual(raised.exception.code, 1)
            self.assertIn("--check cannot be combined with --check-native", errors.getvalue())


class FrostNativeCompilerTests(unittest.TestCase):
    PROGRAM = """fn square(value: Int) -> Int {
    return value * value
}

let answer: Int = square(7)
print(answer)

let count = 0
let total = 0
while count < 4 {
    set count = count + 1
    set total = total + count
}
print(total)

if answer > 40 {
    print(true)
} else {
    print(false)
}
"""

    def test_native_build_defaults_to_o3_and_accepts_an_override(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            source.write_text("print(42)", encoding="utf-8")
            with patch("prototype.compiler.subprocess.run") as run_process:
                def fake_compiler(arguments, **kwargs):
                    output = Path(arguments[arguments.index("-o") + 1])
                    output.write_text("mock executable", encoding="utf-8")
                    return subprocess.CompletedProcess(arguments, 0, "", "")

                run_process.side_effect = fake_compiler
                compile_file(source, root / "default-build", compiler="cc")
                default_args = run_process.call_args.args[0]
                self.assertIn("-O3", default_args)
                self.assertIn("-std=c11", default_args)
                self.assertIn("-pedantic-errors", default_args)
                compile_file(source, root / "debug-build", compiler="cc", optimization_level="0")
                debug_args = run_process.call_args.args[0]
                self.assertIn("-O0", debug_args)

    def test_native_build_links_math_library_on_posix(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            source.write_text("print(42)", encoding="utf-8")
            with patch("prototype.compiler.subprocess.run") as run_process:
                def fake_compiler(arguments, **kwargs):
                    output = Path(arguments[arguments.index("-o") + 1])
                    output.write_text("mock executable", encoding="utf-8")
                    return subprocess.CompletedProcess(arguments, 0, "", "")

                run_process.side_effect = fake_compiler
                compile_file(source, root / "linked-build", compiler="cc")
                arguments = run_process.call_args.args[0]
                if os.name == "nt":
                    self.assertNotIn("-lm", arguments)
                else:
                    self.assertIn("-lm", arguments)
                    self.assertLess(arguments.index("-lm"), arguments.index("-o"))

    def test_default_native_output_uses_platform_executable_suffix(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            source.write_text("print(42)", encoding="utf-8")
            with patch("prototype.compiler.subprocess.run") as run_process:
                def fake_compiler(arguments, **kwargs):
                    output = Path(arguments[arguments.index("-o") + 1])
                    output.write_text("mock executable", encoding="utf-8")
                    return subprocess.CompletedProcess(arguments, 0, "", "")

                run_process.side_effect = fake_compiler
                output = compile_file(source, compiler="cc")

            expected = source.with_suffix(".exe" if os.name == "nt" else "")
            self.assertEqual(output, expected)
            self.assertEqual(output.read_text(encoding="utf-8"), "mock executable")

    def test_native_cpu_flag_is_opt_in(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            source.write_text("print(42)", encoding="utf-8")
            with patch("prototype.compiler.subprocess.run") as run_process:
                def fake_compiler(arguments, **kwargs):
                    output = Path(arguments[arguments.index("-o") + 1])
                    output.write_text("mock executable", encoding="utf-8")
                    return subprocess.CompletedProcess(arguments, 0, "", "")

                run_process.side_effect = fake_compiler
                compile_file(source, root / "portable", compiler="cc")
                portable_args = run_process.call_args.args[0]
                self.assertNotIn("-march=native", portable_args)
                compile_file(source, root / "tuned", compiler="cc", native_cpu=True)
                tuned_args = run_process.call_args.args[0]
                self.assertIn("-march=native", tuned_args)

    def test_native_build_rejects_unknown_optimization_level(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "program.frost"
            source.write_text("print(42)", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "optimization_level"):
                compile_file(source, compiler="cc", optimization_level="fastest")

    def test_generates_c_for_typed_numeric_program(self):
        generated = generate_c(self.PROGRAM)
        self.assertIn("long long f_fn_square(long long f_value);", generated)
        self.assertIn("printf", generated)
        self.assertIn("while", generated)


    def test_native_codegen_keeps_constant_branch_local_scope(self):
        generated = generate_c(
            "if true { let branch_value: Int = 7; print(branch_value) }"
        )
        self.assertIn("{\n        long long f_branch_value = 7;", generated)
        self.assertNotIn("long long f_branch_value;", generated)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_prints_multiple_numeric_and_boolean_values(self):
        source_text = "let value: Int = 42\nlet ratio: Float = 1.5\nprint(value, ratio, true, false)"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "multiple-print.frost"
            executable = root / "multiple-print"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout, "42 1.5 True False\n")
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_empty_and_trailing_comma_print(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "empty-print.frost"
            executable = root / "empty-print"
            source.write_text('print()\nprint(42, 7,)', encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout, "\n42 7\n")
            self.assertEqual(result.stdout.splitlines(), run(source.read_text(encoding="utf-8")))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_literals_variables_and_function_returns(self):
        source_text = chr(10).join([
            'fn echo(value: Text) -> Text { return value }',
            'let label: Text = "FROST"',
            'print("Hello, ", label, "!")',
            'set label = "native"',
            'print(echo(label))',
            'print("Unicode: café")',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text.frost"
            executable = root / "text"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_equality_uses_value_comparison(self):
        source_text = chr(10).join([
            'print("same" == "same")',
            'print("same" != "other")',
            'print("alpha" < "beta")',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-compare.frost"
            executable = root / "text-compare"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_concatenation_and_cleanup(self):
        source_text = chr(10).join([
            'fn greet(name: Text) -> Text { return "Hello, " + name + "!" }',
            'let message: Text = greet("FROST")',
            'print(message)',
            'set message = message + " Welcome."',
            'print(message)',
            'for i in range(3) { print("item") }',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-concat.frost"
            executable = root / "text-concat"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_length_and_unicode_indexing(self):
        source_text = chr(10).join([
            'let word: Text = "Aé🙂Z"',
            'print(len(word))',
            'print(word[0], word[1], word[2], word[3])',
            'print(len(""), len("café"))',
            'print(("Hi " + "there")[3])',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-index.frost"
            executable = root / "text-index"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_search_builtins_match_interpreter(self):
        source_text = chr(10).join([
            'let text: Text = "café and FROST"',
            'print(contains(text, "é"))',
            'print(contains(text, "missing"))',
            'print(starts_with(text, "café"))',
            'print(starts_with(text, "CAFÉ"))',
            'print(ends_with(text, "FROST"))',
            'print(ends_with(text, "frost"))',
            'print(contains(text, ""))',
            'print(starts_with(text, ""))',
            'print(ends_with(text, ""))',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-search.frost"
            executable = root / "text-search"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_index_of_matches_unicode_codepoint_indexes(self):
        source_text = chr(10).join([
            'let text: Text = "Aé🙂Z café"',
            'print(index_of(text, "é"))',
            'print(index_of(text, "🙂"))',
            'print(index_of(text, "café"))',
            'print(index_of(text, "missing"))',
            'print(index_of(text, ""))',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-index-of.frost"
            executable = root / "text-index-of"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_count_matches_non_overlapping_unicode_interpreter(self):
        source_text = chr(10).join([
            'let text: Text = "aaaa café café🙂"',
            'print(count(text, "aa"))',
            'print(count(text, "café"))',
            'print(count(text, "🙂"))',
            'print(count(text, "missing"))',
        ])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-count.frost"
            executable = root / "text-count"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_count_rejects_empty_search(self):
        source_text = 'print(count("abc", ""))'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "empty-count.frost"
            executable = root / "empty-count"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("count cannot search for empty Text", result.stderr)

    def test_native_text_search_rejects_non_text(self):
        for builtin in ("contains", "starts_with", "ends_with"):
            with self.subTest(builtin=builtin), self.assertRaisesRegex(FrostError, "expects Text"):
                compile_source = f'{builtin}(42, "x")'
                generate_c(compile_source)

    def test_native_text_index_requires_integer(self):
        with self.assertRaisesRegex(FrostError, "index must be an Int"):
            generate_c('print("hello"[1.5])')

    def test_native_text_len_requires_text(self):
        with self.assertRaisesRegex(FrostError, "len.*expects text or a list"):
            generate_c("print(len(42))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_index_rejects_negative_and_out_of_range(self):
        for index in ("-1", "3"):
            with self.subTest(index=index), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "bad-index.frost"
                executable = root / "bad-index"
                source.write_text(f'print("abc"[{index}])', encoding="utf-8")
                compile_file(source, executable)
                result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Text index is out of range", result.stderr)

    def test_native_backend_rejects_mixed_text_concatenation(self):
        with self.assertRaisesRegex(FrostError, "Operator '\\+' requires two numbers or two text values"):
            generate_c('print("hello" + 42)')

    def test_native_backend_rejects_unsequenced_user_calls_in_binary_expressions(self):
        source = """
fn next() -> Int {
    return 1
}
print(next() + next())
"""
        with self.assertRaisesRegex(CodegenError, "left-to-right evaluation order"):
            generate_c(source)

    def test_native_backend_rejects_unsequenced_user_calls_in_arguments(self):
        source = """
fn next() -> Int {
    return 1
}
fn combine(left: Int, right: Int) -> Int {
    return left + right
}
print(combine(next(), next()))
"""
        with self.assertRaisesRegex(CodegenError, "left-to-right evaluation order"):
            generate_c(source)

    def test_native_backend_allows_single_user_call_in_expression(self):
        source = """
fn next() -> Int {
    return 41
}
print(next() + 1)
"""
        generated = generate_c(source)
        self.assertIn("f_fn_next()", generated)

    def test_native_backend_requires_typed_function_signatures(self):
        with self.assertRaisesRegex(CodegenError, "needs explicit parameter and return types"):
            generate_c("fn double(value) { return value * 2 }\nprint(double(4))")

    def test_native_backend_rejects_list_programs(self):
        with self.assertRaisesRegex(CodegenError, "does not yet support type List"):
            generate_c("let values = [1, 2]\nprint(values[0])")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_float_print_keeps_float_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "float.frost"
            executable = root / "float"
            source.write_text("print(2.0)\nprint(lerp(0, 2, 0.5))", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["2.0", "1.0"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_float_abs_normalizes_negative_zero_like_interpreter(self):
        source_text = "print(abs(-0.0))\nprint(abs(-2.5))\nprint(abs(0.0))"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "float-abs.frost"
            executable = root / "float-abs"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    def test_native_float_division(self):
        source_text = "fn ratio(a: Int, b: Int) -> Float { return a / b }\nprint(ratio(1, 2))"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "ratio.frost"
            executable = root / "ratio"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["0.5"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_for_range_with_continue_and_break(self):
        source_text = """let total = 0
for value in range(1, 6) {
    if value == 3 {
        continue
    }
    if value == 5 {
        break
    }
    set total = total + value
}
print(total)
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "range.frost"
            executable = root / "range"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["7"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_for_range_negative_step(self):
        source_text = "for value in range(5, 0, -2) { print(value) }"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "range.frost"
            executable = root / "range"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["5", "3", "1"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_division_by_zero_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "division.frost"
            executable = root / "division"
            source.write_text("print(1 / 0)", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("division by zero", result.stderr)


    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_signed_integer_minimum(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "minimum.frost"
            executable = root / "minimum"
            source.write_text("print(-9223372036854775808)", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["-9223372036854775808"])





    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_for_text_iterates_unicode_codepoints(self):
        source_text = """let collected: Text = ""
for character in "Aé🙂Z" {
    print(character)
    set collected = collected + character
}
print(collected)
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-iteration.frost"
            executable = root / "text-iteration"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True, encoding="utf-8")
            self.assertEqual(result.stdout.splitlines(), run(source_text))
            self.assertEqual(result.stdout.splitlines(), ["A", "é", "🙂", "Z", "Aé🙂Z"])

    def test_native_text_iteration_allocates_stable_character_values(self):
        source_text = 'for character in "abc" { print(character) }'
        generated = generate_c(source_text)
        loop_start = generated.index("for (long long frost_internal_text_index_")
        allocation = generated.index("char *f_character = frost_text_alloc(5);", loop_start)
        copy = generated.index("frost_text_copy_at(", allocation)
        self.assertLess(loop_start, allocation)
        self.assertLess(allocation, copy)
        self.assertNotIn("char f_character[5];", generated)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_iteration_value_remains_valid_after_loop(self):
        source_text = """let saved: Text = ""
for character in "Aé🙂Z" {
    if character == "A" {
        set saved = character
    }
}
print(saved)
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-loop-lifetime.frost"
            executable = root / "text-loop-lifetime"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True, encoding="utf-8")
            self.assertEqual(result.stdout.splitlines(), run(source_text))
            self.assertEqual(result.stdout.splitlines(), ["A"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_for_text_handles_empty_values_and_control_flow(self):
        source_text = """let total = 0
for character in "" {
    set total = total + 1
}
for character in "a🙂bc" {
    if character == "🙂" {
        continue
    }
    set total = total + 1
    if character == "b" {
        break
    }
}
print(total)
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-control.frost"
            executable = root / "text-control"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True, encoding="utf-8")
            self.assertEqual(result.stdout.splitlines(), run(source_text))
            self.assertEqual(result.stdout.splitlines(), ["2"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_range_rejects_zero_step_at_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "zero-step.frost"
            executable = root / "zero-step"
            source.write_text("for value in range(0, 5, 0) { print(value) }", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("range step cannot be zero", result.stderr)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_nested_range_loops_keep_independent_indices(self):
        source_text = """let total: Int = 0
for outer in range(2) {
    for inner in range(3) {
        set total = total + outer + inner
    }
}
print(total)
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "nested-ranges.frost"
            executable = root / "nested-ranges"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["9"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_boolean_operators_preserve_short_circuit(self):
        source_text = """print(false and (1 / 0 > 0))
print(true or (1 / 0 > 0))
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "short-circuit.frost"
            executable = root / "short-circuit"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["False", "True"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_function_can_update_global_from_nested_branch(self):
        source_text = """let total: Int = 4
fn update(flag: Bool) -> Unit {
    if flag {
        set total = total + 3
    }
}
update(true)
print(total)
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "global-update.frost"
            executable = root / "global-update"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["7"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_range_temporaries_do_not_collide_with_user_names(self):
        source_text = "let range_start_0 = 42\nfor value in range(2) { print(value) }\nprint(range_start_0)"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "range-name.frost"
            executable = root / "range-name"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["0", "1", "42"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_range_steps_do_not_overflow_at_int_boundaries(self):
        source_text = """for value in range(9223372036854775806, 9223372036854775807, 2) {
    print(value)
}
for value in range(-9223372036854775807, -9223372036854775808, -2) {
    print(value)
}
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "range-boundary.frost"
            executable = root / "range-boundary"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["9223372036854775806", "-9223372036854775807"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_integer_overflow_traps(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "overflow.frost"
            executable = root / "overflow"
            source.write_text("print(9223372036854775807 + 1)", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_compiles_and_runs_native_executable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "program.frost"
            executable = root / "program"
            source.write_text(self.PROGRAM, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["49", "10", "True"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_numeric_example_matches_reference_interpreter(self):
        repository_root = Path(__file__).resolve().parents[1]
        source = repository_root / "examples" / "native_numeric.frost"
        expected = run(source.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            executable = Path(temporary) / ("native-numeric.exe" if os.name == "nt" else "native-numeric")
            compile_file(source, executable)
            result = subprocess.run(
                [str(executable)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
        self.assertEqual(result.stdout.splitlines(), expected)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_numeric_benchmark_matches_both_backends(self):
        root = Path(__file__).resolve().parents[1]
        source = root / "benchmarks" / "numeric_loop.frost"
        program = source.read_text(encoding="utf-8")
        expected = run(program)
        with tempfile.TemporaryDirectory() as temporary:
            executable = Path(temporary) / "benchmark"
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), expected)



    def test_native_backend_requires_exact_64_bit_integer_range(self):
        generated = generate_c("print(1)")
        self.assertIn('_Static_assert(LLONG_MAX == 9223372036854775807LL', generated)
        self.assertIn('_Static_assert(LLONG_MIN == (-9223372036854775807LL - 1LL)', generated)

    def test_native_numeric_builtins_generate_c_helpers(self):
        generated = generate_c("print(abs(-7))\nprint(abs(-2.5))\nprint(min(8, 3, 5))\nprint(max(-2, 4, 1.5))")
        self.assertIn("frost_abs((long long)", generated)
        self.assertIn("frost_abs_f((double)", generated)
        self.assertIn("frost_min_i(", generated)
        self.assertIn("frost_max_f(", generated)

    def test_native_numeric_builtins_reject_non_numeric_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects a number"):
            generate_c('print(abs("ice"))')
        with self.assertRaisesRegex(FrostError, "expects numeric arguments"):
            generate_c("print(min(1, false))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_numeric_builtins_compile_and_run(self):
        source_text = """print(abs(-7))
print(abs(-2.5))
print(min(8, 3, 5))
print(max(-2, 4, 1.5))
print(min(2, 3.5))
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "builtins.frost"
            executable = root / "builtins"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["7", "2.5", "3", "4.0", "2.0"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_abs_detects_integer_minimum_overflow(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "abs-overflow.frost"
            executable = root / "abs-overflow"
            source.write_text("print(abs(-9223372036854775808))", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Int overflow", result.stderr)


    def test_native_lerp_generates_float_helper(self):
        generated = generate_c("print(lerp(0, 10, 0.5))")
        self.assertIn("frost_lerp_f(", generated)

    def test_native_lerp_rejects_non_numeric_arguments(self):
        with self.assertRaisesRegex(FrostError, "numeric arguments"):
            generate_c('print(lerp(0, "ten", 0.5))')

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_lerp_compile_and_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "lerp.frost"
            executable = root / "lerp"
            source.write_text("print(lerp(0, 10, 0.5))\nprint(lerp(10, 20, 1.5))", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["5.0", "25.0"])

    def test_native_clamp_generates_typed_helpers(self):
        generated = generate_c('print(clamp(12, 0, 10))\nprint(clamp(2.5, 0, 2))')
        self.assertIn('frost_clamp_i(', generated)
        self.assertIn('frost_clamp_f(', generated)

    def test_native_clamp_supports_equal_bounds_and_mixed_types(self):
        generated = generate_c('print(clamp(99, 4, 4))\nprint(clamp(1.5, 0, 2))')
        self.assertIn("frost_clamp_i(", generated)
        self.assertIn("frost_clamp_f(", generated)

    def test_native_clamp_rejects_non_numeric_arguments(self):
        with self.assertRaisesRegex(FrostError, 'expects numeric arguments'):
            generate_c('print(clamp(1, false, 3))')

    @unittest.skipUnless(shutil.which('cc') or shutil.which('clang') or shutil.which('gcc'), 'C compiler unavailable')
    def test_native_clamp_compile_and_run(self):
        source_text = 'print(clamp(12, 0, 10))\nprint(clamp(-2, 0, 10))\nprint(clamp(2.5, 0, 2))'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'clamp.frost'
            executable = root / 'clamp'
            source.write_text(source_text, encoding='utf-8')
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ['10', '0', '2.0'])

    @unittest.skipUnless(shutil.which('cc') or shutil.which('clang') or shutil.which('gcc'), 'C compiler unavailable')
    def test_native_clamp_rejects_reversed_bounds_at_runtime(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'clamp-invalid.frost'
            executable = root / 'clamp-invalid'
            source.write_text('print(clamp(2, 5, 1))', encoding='utf-8')
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('clamp lower bound', result.stderr)


    def test_native_assert_generates_checked_runtime_call(self):
        generated = generate_c('assert(2 < 3)\nassert(false, "not ready")')
        self.assertIn("frost_assert((bool)", generated)
        self.assertIn("FROST assertion failed", generated)
        self.assertIn("not ready", generated)

    def test_native_assert_rejects_dynamic_text_message(self):
        with self.assertRaisesRegex(CodegenError, "literal Text"):
            generate_c('let message = "not ready"\nassert(false, message)')

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_assert_compile_and_run(self):
        source_text = 'assert(2 < 3)\nprint(42)\nassert(true, "still valid")'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "assert.frost"
            executable = root / "assert"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["42"])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_assert_failure_reports_message(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "assert-failure.frost"
            executable = root / "assert-failure"
            source.write_text('assert(false, "invariant broken")', encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("FROST error: invariant broken", result.stderr)


    def test_native_numeric_conversions_generate_checked_helpers(self):
        generated = generate_c("print(to_int(4.9))\nprint(to_float(7))")
        self.assertIn("frost_to_int((double)", generated)
        self.assertIn("((double)", generated)
        self.assertIn("#include <math.h>", generated)

    def test_native_numeric_conversions_reject_text(self):
        with self.assertRaisesRegex(CodegenError, "requires a numeric argument"):
            generate_c('print(to_int("42"))')

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_numeric_conversions_compile_and_run(self):
        source_text = "print(to_int(4.9))\nprint(to_int(-4.9))\nprint(to_float(7))\nprint(to_float(2.25))"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "conversions.frost"
            executable = root / "conversions"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), ["4", "-4", "7.0", "2.25"])
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_to_int_rejects_out_of_range_float(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "conversion-overflow.frost"
            executable = root / "conversion-overflow"
            source.write_text("print(to_int(1e30))", encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("to_int result is outside", result.stderr)

    def test_native_floor_and_ceil_codegen_and_type_validation(self):
        generated = generate_c(chr(10).join(["print(floor(2.9))", "print(ceil(-2.1))"]))
        self.assertIn("frost_floor((double)", generated)
        self.assertIn("frost_ceil((double)", generated)
        self.assertIn("floor result is outside", generated)
        self.assertIn("ceil result is outside", generated)
        with self.assertRaisesRegex(FrostError, "expects a number"):
            generate_c('print(floor("2"))')
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            generate_c("print(ceil(1, 2))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_floor_and_ceil_match_interpreter(self):
        source_text = chr(10).join(["print(floor(2.9))", "print(floor(-2.1))", "print(ceil(2.1))", "print(ceil(-2.9))", "print(floor(4))", "print(ceil(4))", "print(floor(9223372036854775807))", "print(ceil(-9223372036854775808))"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "rounding.frost"
            executable = root / "rounding"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    def test_native_round_codegen_and_type_validation(self):
        generated = generate_c(chr(10).join(["print(round(2.5))", "print(round(-2.5))"]))
        self.assertIn("frost_round((double)", generated)
        self.assertIn("round result is outside", generated)
        with self.assertRaisesRegex(FrostError, "expects a number"):
            generate_c('print(round("2"))')
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            generate_c("print(round(1, 2))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_round_matches_interpreter_and_preserves_int_precision(self):
        source_text = chr(10).join(["print(round(2.4))", "print(round(2.5))", "print(round(-2.4))", "print(round(-2.5))", "print(round(4))", "print(round(9223372036854775807))", "print(round(-9223372036854775808))"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "round.frost"
            executable = root / "round"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    def test_native_sign_codegen_and_type_validation(self):
        generated = generate_c(chr(10).join(["print(sign(-2))", "print(sign(0.5))"]))
        self.assertIn("frost_sign_i((long long)", generated)
        self.assertIn("frost_sign_f((double)", generated)
        self.assertIn("sign does not accept NaN", generated)
        with self.assertRaisesRegex(FrostError, "expects a number"):
            generate_c('print(sign("2"))')
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            generate_c("print(sign(1, 2))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_sign_matches_interpreter(self):
        source_text = chr(10).join(["print(sign(-9))", "print(sign(-0.25))", "print(sign(0))", "print(sign(0.0))", "print(sign(0.25))", "print(sign(9))"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "sign.frost"
            executable = root / "sign"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))

    def test_native_sqrt_generates_checked_math_helper(self):
        generated = generate_c("print(sqrt(9))")
        self.assertIn("frost_sqrt((double)", generated)
        self.assertIn("return sqrt(value);", generated)

    def test_native_sqrt_rejects_non_numeric_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects a number"):
            generate_c('print(sqrt("nine"))')
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            generate_c("print(sqrt(1, 2))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_sqrt_matches_interpreter_and_rejects_negative_values(self):
        source_text = "print(sqrt(9))\nprint(sqrt(2.25))\nprint(sqrt(0))"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "sqrt.frost"
            executable = root / "sqrt"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))
            negative = root / "sqrt-negative.frost"
            negative_executable = root / "sqrt-negative"
            negative.write_text("print(sqrt(-1))", encoding="utf-8")
            compile_file(negative, negative_executable)
            failed = subprocess.run([str(negative_executable)], capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("sqrt requires a non-negative number", failed.stderr)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_float_non_finite_values_match_interpreter(self):
        source_text = chr(10).join(["print(1e308 * 1e308)", "print(-(1e308 * 1e308))", "print((1e308 * 1e308) - (1e308 * 1e308))"])
        expected = run(source_text)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "non-finite.frost"
            executable = root / "non-finite"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.splitlines(), expected)
            self.assertEqual(expected, ["inf", "-inf", "nan"])


    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_to_int_rejects_infinity_and_nan(self):
        expressions = [
            "1e308 * 1e308",
            "-(1e308 * 1e308)",
            "(1e308 * 1e308) - (1e308 * 1e308)",
        ]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for index, expression in enumerate(expressions):
                with self.subTest(expression=expression):
                    source = root / f"non-finite-conversion-{index}.frost"
                    executable = root / f"non-finite-conversion-{index}"
                    source.write_text(f"print(to_int({expression}))", encoding="utf-8")
                    compile_file(source, executable)
                    result = subprocess.run([str(executable)], capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("to_int result is outside", result.stderr)

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_is_empty_and_repeat_value(self):
        source_text = """print(is_empty(""))
print(is_empty("é"))
print(repeat_value("é🙂", 3))
print(repeat_value("FROST", 0))
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "text-builtins.frost"
            executable = root / "text-builtins"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, check=True, encoding="utf-8")
            self.assertEqual(result.stdout.splitlines(), run(source_text))
            self.assertEqual(result.stdout.splitlines(), ["True", "False", "é🙂é🙂é🙂", ""])

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_repeat_value_rejects_negative_count(self):
        source_text = 'print(repeat_value("x", -1))'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "repeat-negative.frost"
            executable = root / "repeat-negative"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("repeat_value count cannot be negative", result.stderr)


    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_text_example_matches_reference_interpreter(self):
        repository_root = Path(__file__).resolve().parents[1]
        source = repository_root / "examples" / "native_text.frost"
        expected = run(source.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            executable = Path(temporary) / ("native-text.exe" if os.name == "nt" else "native-text")
            compile_file(source, executable)
            result = subprocess.run(
                [str(executable)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
        self.assertEqual(result.stdout.splitlines(), expected)

    def test_native_to_text_supports_int_bool_and_text(self):
        generated = generate_c('print(to_text(42))\\nprint(to_text(true))\\nprint(to_text("FROST"))')
        self.assertIn("frost_int_to_text((long long)", generated)
        self.assertIn('("True" : "False")', generated)

    def test_native_to_text_rejects_float_without_changing_formatting(self):
        with self.assertRaisesRegex(CodegenError, "supports Int, Bool, and Text"):
            generate_c("print(to_text(2.5))")

    @unittest.skipUnless(shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), "C compiler unavailable")
    def test_native_to_text_matches_reference_interpreter(self):
        source_text = 'print(to_text(0))\\nprint(to_text(-9223372036854775808))\\nprint(to_text(true))\\nprint(to_text(false))\\nprint(to_text("hello"))'
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "to-text.frost"
            executable = root / "to-text"
            source.write_text(source_text, encoding="utf-8")
            compile_file(source, executable)
            result = subprocess.run([str(executable)], capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(result.stdout.splitlines(), run(source_text))


if __name__ == "__main__":
    unittest.main()
