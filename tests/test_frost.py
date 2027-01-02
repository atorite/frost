import unittest
from unittest.mock import patch
from pathlib import Path

from prototype.frost import Environment, FrostError, SourceMap, check_source, format_diagnostic, lex, run


class FrostPrototypeTests(unittest.TestCase):
    def test_parser_nesting_diagnostic_includes_filename_and_caret(self):
        source = "print(" + "(" * 200 + "1" + ")" * 200 + ")"
        with self.assertRaises(FrostError) as caught:
            check_source(source, "nested.frost")
        message = str(caught.exception)
        self.assertIn("nested.frost:1:", message)
        self.assertIn("Maximum parser nesting depth (128) exceeded", message)
        self.assertIn("^", message)

    def test_parser_syntax_diagnostic_includes_filename_and_caret(self):
        with self.assertRaises(FrostError) as caught:
            check_source("let answer = (1 + )", "syntax.frost")
        message = str(caught.exception)
        self.assertIn("syntax.frost:1:", message)
        self.assertIn("^", message)

    def test_parser_reports_excessive_expression_nesting_without_traceback(self):
        source = "print(" + "(" * 200 + "1" + ")" * 200 + ")"
        with self.assertRaisesRegex(FrostError, "Maximum parser nesting depth"):
            run(source)

    def test_parser_reports_excessive_block_nesting_without_traceback(self):
        source = "if true {" * 200 + "print(1)" + "}" * 200
        with self.assertRaisesRegex(FrostError, "Maximum parser nesting depth"):
            run(source)

    def test_parser_reports_excessive_generic_type_nesting_without_traceback(self):
        nested_type = "List<" * 200 + "Int" + ">" * 200
        source = f"value: {nested_type} = []"
        with self.assertRaisesRegex(FrostError, "Maximum parser nesting depth"):
            run(source)

    def test_parser_accepts_generic_types_below_nesting_limit(self):
        nested_type = "List<" * 64 + "Int" + ">" * 64
        self.assertEqual(run(f"value: {nested_type} = []\nprint(42)"), ["42"])

    def test_copy_creates_independent_list_and_preserves_element_type(self):
        source = "original: List[Int] = [1, 2]\ncloned: List[Int] = copy(original)\npush(cloned, 3)\nprint(original)\nprint(cloned)"
        self.assertEqual(run(source), ["[1, 2]", "[1, 2, 3]"])

    def test_copy_accepts_text_and_rejects_other_values(self):
        self.assertEqual(run('print(copy("FROST"))'), ["FROST"])
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("print(copy(42))")
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            run("print(copy())")

    def test_copy_rejects_invalid_types_statically(self):
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("print(copy(true))")

    def test_environment_lookup_and_assignment_handle_deep_scope_chains(self):
        root = Environment({"answer": 41})
        current = root
        for _ in range(1500):
            current = Environment({}, current)

        self.assertTrue(current.contains("answer"))
        self.assertFalse(current.contains("missing"))
        self.assertEqual(current.get("answer"), 41)
        root.values["unit_value"] = None
        self.assertIsNone(current.get("unit_value"))
        current.assign("answer", 42)
        self.assertEqual(root.values["answer"], 42)
        with self.assertRaisesRegex(FrostError, "Cannot assign to unknown variable"):
            current.assign("missing", 0)

    def test_lexer_skips_source_map_work_for_valid_source(self):
        with patch("prototype.frost.SourceMap.from_source") as build_map:
            self.assertEqual([token.value for token in lex("let value = 42") if token.kind == "NUMBER"], ["42"])
            build_map.assert_not_called()

    def test_lexer_records_exact_source_offsets(self):
        source = "let value = 12\nprint(value)"
        tokens = lex(source)
        value_token = next(token for token in tokens if token.kind == "NUMBER")
        self.assertEqual(source[value_token.start:value_token.end], "12")
        self.assertEqual((value_token.line, value_token.column), (1, 13))
        eof = tokens[-1]
        self.assertEqual((eof.start, eof.end), (len(source), len(source)))

    def test_lexer_accepts_scientific_notation_numbers(self):
        source = "let a = 1e3\nlet b = 1.25e-2\nlet c = 6E+2"
        numbers = [token.value for token in lex(source) if token.kind == "NUMBER"]
        self.assertEqual(numbers, ["1e3", "1.25e-2", "6E+2"])

    def test_interpreter_evaluates_scientific_notation_numbers(self):
        self.assertEqual(
            run("print(1e3)\nprint(1.25e-2)\nprint(6E+2)"),
            ["1000.0", "0.0125", "600.0"],
        )

    def test_interpreter_rejects_non_finite_float_literal(self):
        with self.assertRaisesRegex(FrostError, "Float literal must be finite"):
            run("print(1e999)")

    def test_lexer_offsets_include_multiline_source(self):
        source = "let x = 1\nprint(x)"
        tokens = lex(source)
        print_token = next(token for token in tokens if token.value == "print")
        self.assertEqual(source[print_token.start:print_token.end], "print")
        self.assertEqual((print_token.line, print_token.column), (2, 1))

    def test_source_map_resolves_offsets_across_lines(self):
        source = "first\nsecond\nthird"
        source_map = SourceMap.from_source(source)
        location = source_map.location(source.index("third") + 2)
        self.assertEqual((location.offset, location.line, location.column), (15, 3, 3))
        self.assertEqual(source_map.line_text(2), "second")

    def test_source_map_handles_empty_and_trailing_lines(self):
        empty = SourceMap.from_source("")
        self.assertEqual((empty.location(0).line, empty.location(0).column), (1, 1))
        source_map = SourceMap.from_source("one\n")
        self.assertEqual(source_map.line_text(2), "")
        self.assertEqual((source_map.location(4).line, source_map.location(4).column), (2, 1))

    def test_lexer_accepts_windows_crlf_line_endings_and_preserves_offsets(self):
        source = "let value = 1\r\nprint(value)"
        tokens = lex(source)
        print_token = next(token for token in tokens if token.value == "print")
        self.assertEqual(source[print_token.start:print_token.end], "print")
        self.assertEqual((print_token.line, print_token.column), (2, 1))

    def test_interpreter_runs_programs_with_crlf_and_cr_line_endings(self):
        for newline in ("\r\n", "\r"):
            with self.subTest(newline=repr(newline)):
                source = newline.join(("let value = 20", "set value = value + 22", "print(value)"))
                self.assertEqual(run(source), ["42"])

    def test_lexer_accepts_old_mac_cr_line_endings(self):
        source = "let value = 1\rprint(value)"
        tokens = lex(source)
        print_token = next(token for token in tokens if token.value == "print")
        self.assertEqual((print_token.line, print_token.column), (2, 1))

    def test_source_map_handles_crlf_and_cr_line_endings(self):
        source = "one\r\ntwo\rthree"
        source_map = SourceMap.from_source(source)
        offset = source.index("three") + 2
        location = source_map.location(offset)
        self.assertEqual((location.line, location.column), (3, 3))
        self.assertEqual(source_map.line_text(1), "one")
        self.assertEqual(source_map.line_text(2), "two")
        self.assertEqual(source_map.line_text(3), "three")

    def test_format_diagnostic_points_to_exact_source_column(self):
        source = "let answer = 40 + @"
        diagnostic = format_diagnostic(
            SourceMap.from_source(source), source.index("@"), "Unexpected character '@'", "main.frost"
        )
        self.assertEqual(
            diagnostic,
            "main.frost:1:19: Unexpected character '@'\n"
            "  |\n"
            "1 | let answer = 40 + @\n"
            "  |                   ^",
        )

    def test_format_diagnostic_handles_multiline_and_tabs(self):
        source = "fn main() {\n\tprint(@)\n}"
        diagnostic = format_diagnostic(
            SourceMap.from_source(source), source.index("@"), "Unexpected character '@'"
        )
        self.assertEqual(
            diagnostic,
            "<source>:2:8: Unexpected character '@'\n"
            "  |\n"
            "2 |     print(@)\n"
            "  |           ^",
        )

    def test_source_map_rejects_invalid_offsets_and_lines(self):
        source_map = SourceMap.from_source("one")
        with self.assertRaises(ValueError):
            source_map.location(-1)
        with self.assertRaises(ValueError):
            source_map.location(4)
        with self.assertRaises(ValueError):
            source_map.line_text(2)

    def test_variables_and_arithmetic(self):
        self.assertEqual(run("let answer = (6 * 7) + 1\nprint(answer)"), ["43"])

    def test_text(self):
        self.assertEqual(run('let word = "hello"\nprint(word)'), ["hello"])

    def test_print_multiple_values_with_spaces(self):
        self.assertEqual(run('name = "FROST"\nscore = 42\nprint(name, score, true)'), ["FROST 42 True"])

    def test_print_allows_empty_arguments_and_trailing_comma(self):
        self.assertEqual(run('print()\nprint("ready", 42,)'), ["", "ready 42"])

    def test_print_multiple_values_evaluates_left_to_right_once(self):
        source = "let count = 0\nfn next() -> Int { set count = count + 1; return count }\nprint(next(), next(), count)"
        self.assertEqual(run(source), ["1 2 2"])

    def test_print_rejects_unit_values(self):
        with self.assertRaisesRegex(FrostError, "Cannot print a Unit value"):
            run('fn announce() { print("ready") }\nprint(announce(), 2)')

    def test_operator_precedence(self):
        self.assertEqual(run("print(2 + 3 * 4)"), ["14"])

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

    def test_function_with_return(self):
        source = 'fn greet(name) {\n return "Hello, " + name\n}\nprint(greet("World"))'
        self.assertEqual(run(source), ["Hello, World"])

    def test_function_without_return(self):
        source = 'fn announce() { print("ready") }\nannounce()'
        self.assertEqual(run(source), ["ready"])

    def test_function_local_scope(self):
        source = "fn value() { let number = 8; return number }\nprint(value())"
        self.assertEqual(run(source), ["8"])

    def test_function_can_read_global(self):
        source = "let amount = 10\nfn total() { return amount + 5 }\nprint(total())"
        self.assertEqual(run(source), ["15"])

    def test_nested_function_calls(self):
        source = (
            "fn double(n) { return n * 2 }\n"
            "fn add_one(n) { return double(n) + 1 }\n"
            "print(add_one(20))"
        )
        self.assertEqual(run(source), ["41"])

    def test_function_argument_count(self):
        with self.assertRaisesRegex(FrostError, "expects 1 arguments"):
            run("fn one(x) { return x }\nprint(one())")

    def test_unknown_function(self):
        with self.assertRaisesRegex(FrostError, "Unknown function"):
            run("print(missing())")

    def test_duplicate_function_parameters(self):
        with self.assertRaisesRegex(FrostError, "duplicate parameter"):
            run("fn invalid(value, value) { return value }")

    def test_recursion_depth_is_bounded(self):
        with self.assertRaisesRegex(FrostError, "Maximum function call depth"):
            run("fn repeat() { repeat() }\nrepeat()")

    def test_duplicate_function(self):
        with self.assertRaisesRegex(FrostError, "already declared"):
            run("fn same() {}\nfn same() {}")

    def test_return_outside_function(self):
        with self.assertRaisesRegex(FrostError, "only be used inside"):
            run("return 4")

    def test_unknown_variable(self):
        with self.assertRaises(FrostError):
            run("print(missing)")

    def test_duplicate_variable(self):
        with self.assertRaises(FrostError):
            run("let x = 1\nlet x = 2")

    def test_division_by_zero(self):
        with self.assertRaisesRegex(FrostError, "Invalid operation"):
            run("print(1 / 0)")

    def test_unary_operator_rejects_text(self):
        with self.assertRaisesRegex(FrostError, "requires a number"):
            run('print(-"cold")')

    def test_booleans(self):
        self.assertEqual(run("print(true)\nprint(false)"), ["True", "False"])

    def test_comparisons(self):
        source = "print(2 < 3)\nprint(4 >= 4)\nprint(5 != 6)\nprint(5 == 5)"
        self.assertEqual(run(source), ["True", "True", "True", "True"])

    def test_numeric_equality_allows_int_float_widening(self):
        self.assertEqual(run("print(1 == 1.0)\nprint(1 != 1.0)"), ["True", "False"])

    def test_boolean_is_not_equal_to_integer(self):
        with self.assertRaisesRegex(FrostError, "Cannot compare Bool with Int"):
            run("print(true == 1)")

    def test_boolean_precedence(self):
        self.assertEqual(run("print(true or false and false)"), ["True"])

    def test_boolean_not(self):
        self.assertEqual(run("print(not false)"), ["True"])

    def test_if_branch(self):
        self.assertEqual(run('if 3 > 2 { print("yes") }'), ["yes"])

    def test_else_branch_and_following_statement(self):
        source = 'if false { print("wrong") } else { print("right") }\nprint("after")'
        self.assertEqual(run(source), ["right", "after"])

    def test_if_without_else_keeps_newline_separator(self):
        source = 'if true { print("inside") }\nprint("outside")'
        self.assertEqual(run(source), ["inside", "outside"])

    def test_else_if(self):
        source = 'if false { print("a") } else if true { print("b") } else { print("c") }'
        self.assertEqual(run(source), ["b"])

    def test_if_requires_boolean(self):
        with self.assertRaisesRegex(FrostError, "must be a boolean"):
            run("if 1 { print(1) }")

    def test_boolean_short_circuit_and(self):
        self.assertEqual(run("fn risky() -> Bool { let ignored = 1 / 0; return true }\nprint(false and risky())"), ["False"])

    def test_boolean_short_circuit_or(self):
        self.assertEqual(run("fn risky() -> Bool { let ignored = 1 / 0; return false }\nprint(true or risky())"), ["True"])

    def test_logical_operator_requires_booleans(self):
        with self.assertRaisesRegex(FrostError, "requires booleans"):
            run("print(1 and true)")

    def test_comparison_rejects_mixed_types(self):
        with self.assertRaisesRegex(FrostError, "requires two numbers or two text"):
            run('print(1 < "2")')

    def test_set_assignment(self):
        self.assertEqual(run("let count = 1\nset count = count + 1\nprint(count)"), ["2"])

    def test_while_loop(self):
        source = "let count = 0\nwhile count < 4 {\n set count = count + 1\n}\nprint(count)"
        self.assertEqual(run(source), ["4"])

    def test_while_loop_outputs(self):
        source = 'let count = 0\nwhile count < 3 {\n print(count)\n set count = count + 1\n}'
        self.assertEqual(run(source), ["0", "1", "2"])

    def test_while_requires_boolean(self):
        with self.assertRaisesRegex(FrostError, "must be a boolean"):
            run("while 1 { print(1) }")

    def test_loop_iteration_limit(self):
        with self.assertRaisesRegex(FrostError, "Maximum loop iteration count"):
            run("while true {}")

    def test_function_can_assign_outer_variable(self):
        source = "let total = 1\nfn update() { set total = total + 4 }\nupdate()\nprint(total)"
        self.assertEqual(run(source), ["5"])

    def test_static_checker_rejects_text_subtraction(self):
        with self.assertRaisesRegex(FrostError, "requires numbers"):
            run('let label = "ice"\nprint(label - 2)')

    def test_static_checker_rejects_non_boolean_condition(self):
        with self.assertRaisesRegex(FrostError, "must be a boolean"):
            run('if "yes" { print("wrong") }')

    def test_static_checker_rejects_incompatible_assignment(self):
        with self.assertRaisesRegex(FrostError, "Cannot assign Text"):
            run('let score = 10\nset score = "ten"')

    def test_static_checker_rejects_unknown_variable(self):
        with self.assertRaisesRegex(FrostError, "Unknown variable"):
            run("print(not_declared)")

    def test_static_checker_allows_int_to_float_assignment(self):
        self.assertEqual(run("let value = 1.5\nset value = 2\nprint(value)"), ["2"])

    def test_if_block_has_local_scope(self):
        with self.assertRaisesRegex(FrostError, "Unknown variable"):
            run("if true { let hidden = 1 }\nprint(hidden)")

    def test_while_block_has_local_scope(self):
        with self.assertRaisesRegex(FrostError, "Unknown variable"):
            run("while false { let hidden = 1 }\nprint(hidden)")

    def test_if_block_can_update_outer_variable(self):
        self.assertEqual(run("let count = 1\nif true { set count = 9 }\nprint(count)"), ["9"])

    def test_typed_variable_annotation(self):
        self.assertEqual(run("let score: Int = 42\nprint(score)"), ["42"])

    def test_typed_variable_rejects_wrong_initializer(self):
        with self.assertRaisesRegex(FrostError, "declared Int but initialized with Text"):
            run('let score: Int = "forty-two"')

    def test_typed_function_signature(self):
        source = "fn double(value: Int) -> Int { return value * 2 }\nprint(double(21))"
        self.assertEqual(run(source), ["42"])

    def test_typed_function_rejects_wrong_argument(self):
        source = 'fn double(value: Int) -> Int { return value * 2 }\nprint(double("21"))'
        with self.assertRaisesRegex(FrostError, "must be Int, got Text"):
            run(source)

    def test_typed_function_rejects_wrong_return(self):
        with self.assertRaisesRegex(FrostError, "must return Int, got Text"):
            run('fn answer() -> Int { return "forty-two" }')

    def test_typed_function_requires_all_return_paths(self):
        source = "fn choose(flag: Bool) -> Int { if flag { return 1 } }"
        with self.assertRaisesRegex(FrostError, "must return Int on every path"):
            run(source)

    def test_typed_function_with_complete_branches(self):
        source = "fn choose(flag: Bool) -> Int { if flag { return 1 } else { return 2 } }\nprint(choose(false))"
        self.assertEqual(run(source), ["2"])

    def test_unannotated_function_return_type_is_inferred(self):
        source = "fn answer() { return 42 }\nlet value: Int = answer()\nprint(value)"
        self.assertEqual(run(source), ["42"])

    def test_unannotated_function_can_infer_text_return(self):
        self.assertEqual(run('fn greeting() { return "hello" }\nprint(greeting())'), ["hello"])

    def test_unannotated_function_return_can_be_called_before_definition(self):
        source = "print(answer())\nfn answer() { return 42 }"
        self.assertEqual(run(source), ["42"])

    def test_unannotated_function_with_no_return_is_unit(self):
        self.assertEqual(run('fn announce() { print("ready") }\nannounce()'), ["ready"])

    def test_unit_value_cannot_be_printed(self):
        with self.assertRaisesRegex(FrostError, "Cannot print a Unit value"):
            run('fn announce() { print("ready") }\nprint(announce())')

    def test_unannotated_function_rejects_inconsistent_return_types(self):
        source = 'fn choose(flag: Bool) { if flag { return 1 } else { return "one" } }'
        with self.assertRaisesRegex(FrostError, "inconsistent return types"):
            run(source)

    def test_unknown_type_name_is_rejected(self):
        with self.assertRaisesRegex(FrostError, "Unknown type"):
            run("let value: Number = 3")

    def test_typed_float_accepts_int_widening(self):
        self.assertEqual(run("fn widen(value: Float) -> Float { return value }\nprint(widen(3))"), ["3"])

    def test_list_literal_indexing_and_push(self):
        source = "let values: List<Int> = [3, 4]\npush(values, 5)\nprint(values[2])\nprint(len(values))"
        self.assertEqual(run(source), ["5", "3"])

    def test_list_infers_element_type(self):
        self.assertEqual(run('let words = ["cold", "frost"]\nprint(words[1])'), ["frost"])

    def test_nested_list_indexing(self):
        self.assertEqual(run("let matrix = [[1, 2], [3, 4]]\nprint(matrix[1][0])"), ["3"])

    def test_text_indexing(self):
        self.assertEqual(run('print("FROST"[1])'), ["R"])

    def test_list_rejects_mixed_element_types(self):
        with self.assertRaisesRegex(FrostError, "List elements must have compatible types"):
            run('let values = [1, "two"]')

    def test_typed_list_rejects_wrong_element_type(self):
        with self.assertRaisesRegex(FrostError, "declared List"):
            run('let values: List<Int> = ["one"]')

    def test_push_rejects_wrong_element_type(self):
        with self.assertRaisesRegex(FrostError, "Cannot push Text into List"):
            run('let values: List<Int> = [1]\npush(values, "two")')

    def test_index_requires_integer(self):
        with self.assertRaisesRegex(FrostError, "index must be an Int"):
            run("let values = [1, 2]\nprint(values[1.5])")

    def test_negative_index_is_rejected(self):
        with self.assertRaisesRegex(FrostError, "Negative indices"):
            run("let values = [1, 2]\nprint(values[-1])")

    def test_out_of_range_index_is_reported(self):
        with self.assertRaisesRegex(FrostError, "Index is out of range"):
            run("let values = [1]\nprint(values[3])")

    def test_len_rejects_unsupported_type(self):
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("print(len(12))")

    def test_typed_list_function(self):
        source = "fn first(values: List<Int>) -> Int { return values[0] }\nprint(first([8, 9]))"
        self.assertEqual(run(source), ["8"])

    def test_break_exits_while_loop(self):
        source = "let count = 0\nwhile true {\n set count = count + 1\n if count == 3 { break }\n}\nprint(count)"
        self.assertEqual(run(source), ["3"])

    def test_continue_skips_to_next_iteration(self):
        source = "let count = 0\nlet total = 0\nwhile count < 5 {\n set count = count + 1\n if count == 3 { continue }\n set total = total + count\n}\nprint(total)"
        self.assertEqual(run(source), ["12"])

    def test_nested_loop_break_only_exits_inner_loop(self):
        source = "let outer = 0\nwhile outer < 2 {\n let inner = 0\n while true { set inner = inner + 1; break }\n set outer = outer + 1\n}\nprint(outer)"
        self.assertEqual(run(source), ["2"])

    def test_break_outside_loop_is_rejected(self):
        with self.assertRaisesRegex(FrostError, "only be used inside a while loop"):
            run("break")

    def test_continue_outside_loop_is_rejected(self):
        with self.assertRaisesRegex(FrostError, "only be used inside a while loop"):
            run("continue")

    def test_empty_list_infers_type_after_first_push(self):
        self.assertEqual(run("let values = []\npush(values, 7)\nprint(values[0])"), ["7"])

    def test_collection_tools_example_runs(self):
        example_path = Path(__file__).resolve().parents[1] / "examples" / "collection_tools.frost"
        self.assertEqual(
            run(example_path.read_text(encoding="utf-8")),
            ["Original:", "[4, 2, 4, 1, 2]", "Sorted copy:", "[1, 2, 2, 4, 4]", "Unique, preserving order:", "[4, 2, 1]", "First and last:", "4", "2", "First three:", "[4, 2, 4]", "After first two:", "[4, 1, 2]", "Alphabetical words:", "[apple, banana, pear]", "Any enabled:", "True", "All enabled:", "False", "Find banana:", "2", "Extended words:", "[pear, apple, banana, orange]", "One language", "[20, 30]", "False", "True", "[]", "[10]", "[2, 4, 6, 8]", "[2, 4]", "FROST FROST ", "[2, 4, 2, 4]"],
        )

    def test_text_processing_example_runs(self):
        example_path = Path(__file__).resolve().parents[1] / "examples" / "text_processing.frost"
        self.assertEqual(
            run(example_path.read_text(encoding="utf-8")),
            ["FROST makes text useful", "FROST MAKES TEXT USEFUL", "build with frost", "True", "True", "FROST makes text powerful", "3", "compiler | interpreter | tooling", "2", "TSORF"],
        )

    def test_collections_example_runs(self):
        example_path = Path(__file__).resolve().parents[1] / "examples" / "collections.frost"
        self.assertEqual(
            run(example_path.read_text(encoding="utf-8")),
            ["Score count:", "5", "Total:", "80", "Average:", "16.0", "Number of 18s:", "2", "Contains 25:", "True", "Reversed scores:", "[25, 18, 7, 18, 12]", "Loop total:", "80"],
        )

    def test_hello_example_runs(self):
        example_path = Path(__file__).resolve().parents[1] / "examples" / "hello.frost"
        self.assertEqual(
            run(example_path.read_text(encoding="utf-8")),
            ["Hello, FROST", "42", "3", "1", "3", "6", "12", "3", "4", "10"],
        )

    def test_for_loop_over_list(self):
        source = "let total = 0\nfor value in [1, 2, 3] { set total = total + value }\nprint(total)"
        self.assertEqual(run(source), ["6"])

    def test_for_loop_over_text(self):
        self.assertEqual(run('for letter in "ice" { print(letter) }'), ["i", "c", "e"])

    def test_for_loop_over_range(self):
        self.assertEqual(run("for value in range(2, 7, 2) { print(value) }"), ["2", "4", "6"])

    def test_for_loop_break_and_continue(self):
        source = "for value in range(6) { if value == 2 { continue }; if value == 4 { break }; print(value) }"
        self.assertEqual(run(source), ["0", "1", "3"])

    def test_for_loop_variable_has_local_scope(self):
        with self.assertRaisesRegex(FrostError, "Unknown variable"):
            run("for value in [1] {}\nprint(value)")

    def test_for_loop_rejects_non_iterable(self):
        with self.assertRaisesRegex(FrostError, "requires a list or text"):
            run("for value in 12 {}")

    def test_range_rejects_zero_step(self):
        with self.assertRaisesRegex(FrostError, "step cannot be zero"):
            run("print(range(0, 5, 0))")

    def test_range_rejects_non_integer_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects Int arguments"):
            run("print(range(1.5))")

    def test_range_limits_collection_size(self):
        with self.assertRaisesRegex(FrostError, "maximum collection size"):
            run("print(range(100001))")

    def test_int_literal_outside_signed_64_bit_range(self):
        with self.assertRaisesRegex(FrostError, "outside the signed 64-bit range"):
            run("print(9223372036854775808)")

    def test_signed_64_bit_minimum_is_valid(self):
        self.assertEqual(run("print(-9223372036854775808)"), ["-9223372036854775808"])

    def test_integer_addition_overflow_is_reported(self):
        with self.assertRaisesRegex(FrostError, "Int overflow"):
            run("print(9223372036854775807 + 1)")

    def test_integer_negation_overflow_is_reported(self):
        with self.assertRaisesRegex(FrostError, "Int overflow"):
            run("print(-(-9223372036854775808))")

    def test_unexpected_character(self):
        with self.assertRaisesRegex(FrostError, "Unexpected character"):
            run("print(1 @ 2)")


    def test_function_local_can_shadow_global_without_changing_it(self):
        source = "let value = 3\nfn read() { let value = 8; return value }\nprint(read())\nprint(value)"
        self.assertEqual(run(source), ["8", "3"])

    def test_if_block_local_can_shadow_outer_variable(self):
        source = "let value = 3\nif true { let value = 8; print(value) }\nprint(value)"
        self.assertEqual(run(source), ["8", "3"])

    def test_while_block_local_shadow_does_not_change_outer_type(self):
        source = 'let value = 3\nwhile false { let value = "cold" }\nprint(value)'
        self.assertEqual(run(source), ["3"])

    def test_duplicate_local_declaration_in_same_scope_is_rejected(self):
        with self.assertRaisesRegex(FrostError, "already declared"):
            run("fn invalid() { let value = 1; let value = 2 }")


    def test_function_return_type_infers_from_local_variable(self):
        source = "fn answer() { let value = 42; return value }\nlet result: Int = answer()\nprint(result)"
        self.assertEqual(run(source), ["42"])

    def test_function_return_type_infers_from_nested_branch_local(self):
        source = "fn choose(flag: Bool) { if flag { let answer = 7; return answer } else { let answer = 9; return answer } }\nlet result: Int = choose(false)\nprint(result)"
        self.assertEqual(run(source), ["9"])

    def test_local_return_type_inference_rejects_wrong_annotation(self):
        source = "fn answer() { let value = 42; return value }\nlet result: Text = answer()"
        with self.assertRaisesRegex(FrostError, "declared Text but initialized with Int"):
            run(source)


    def test_abs_builtin_for_int_and_float(self):
        self.assertEqual(run("print(abs(-7))\nprint(abs(-2.5))"), ["7", "2.5"])

    def test_abs_rejects_boolean(self):
        with self.assertRaisesRegex(FrostError, "abs.*number"):
            run("print(abs(true))")

    def test_abs_detects_signed_integer_minimum_overflow(self):
        with self.assertRaisesRegex(FrostError, "outside the signed 64-bit range"):
            run("print(abs(-9223372036854775808))")

    def test_min_and_max_accept_multiple_numeric_values(self):
        self.assertEqual(
            run("print(min(8, 3, 5))\nprint(max(-2, 4, 1.5))"),
            ["3", "4"],
        )

    def test_min_and_max_reject_non_numeric_values(self):
        with self.assertRaisesRegex(FrostError, "min.*numeric"):
            run('print(min(1, "two"))')

    def test_min_and_max_require_two_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects at least 2"):
            run("print(max(1))")

    def test_numeric_builtins_are_checked_statically(self):
        with self.assertRaisesRegex(FrostError, "abs.*number"):
            run('print(abs("ice"))')
        with self.assertRaisesRegex(FrostError, "max.*numeric"):
            run('print(max(1, false))')

    def test_lerp_interpolates_numeric_values(self):
        self.assertEqual(
            run('print(lerp(0, 10, 0.5))\nprint(lerp(10, 20, 0))\nprint(lerp(10, 20, 1))\nprint(lerp(10, 20, 1.5))'),
            ["5.0", "10.0", "20.0", "25.0"],
        )

    def test_lerp_rejects_invalid_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects 3 arguments"):
            run("print(lerp(0, 10))")
        with self.assertRaisesRegex(FrostError, "numeric arguments"):
            run('print(lerp(0, "ten", 0.5))')

    def test_sum_and_average_numeric_list_builtins(self):
        self.assertEqual(
            run('print(sum([1, 2, 3]))\nprint(sum([1.5, 2.5]))\nprint(average([2, 4, 6]))'),
            ["6", "4.0", "4.0"],
        )

    def test_sum_and_average_reject_invalid_lists(self):
        with self.assertRaisesRegex(FrostError, "numeric list"):
            run('print(sum(["a", "b"]))')
        with self.assertRaisesRegex(FrostError, "empty list"):
            run("print(average([]))")

    def test_insert_pop_and_remove_at_mutate_lists(self):
        self.assertEqual(
            run('let values: List[Int] = [1, 3]\ninsert(values, 1, 2)\nprint(values)\nprint(pop(values))\nprint(remove_at(values, 0))\nprint(values)'),
            ["[1, 2, 3]", "3", "1", "[2]"],
        )

    def test_list_mutation_checks_indexes_and_types(self):
        with self.assertRaisesRegex(FrostError, "index is out of range"):
            run("let values = [1, 2]\ninsert(values, 3, 4)")
        with self.assertRaisesRegex(FrostError, "index must be an Int"):
            run('let values = [1, 2]\nremove_at(values, "zero")')
        with self.assertRaisesRegex(FrostError, "Cannot insert"):
            run('let values: List[Int] = [1]\ninsert(values, 0, "text")')
        with self.assertRaisesRegex(FrostError, "index is out of range"):
            run("let values = [1]\npop(values)\npop(values)")

    def test_sum_detects_signed_integer_overflow(self):
        with self.assertRaisesRegex(FrostError, "Int overflow"):
            run("print(sum([9223372036854775807, 1]))")

    def test_push_enforces_collection_size_limit(self):
        source = "let values = []\nlet index = 0\nwhile index < 100000 {\n    push(values, index)\n    set index = index + 1\n}\npush(values, 100000)"
        with self.assertRaisesRegex(FrostError, "maximum collection size"):
            run(source)

    def test_index_of_any_all_and_extend(self):
        self.assertEqual(
            run('let values: List<Int> = [2, 4]\nextend(values, [6, 8])\nprint(values)\nprint(index_of(values, 6))\nprint(index_of(values, 9))\nprint(index_of("FROST", "OS"))\nprint(any([false, true, false]))\nprint(all([true, true]))\nprint(any([]))\nprint(all([]))'),
            ["[2, 4, 6, 8]", "2", "-1", "2", "True", "True", "False", "True"],
        )

    def test_index_of_any_all_and_extend_validate_types(self):
        with self.assertRaisesRegex(FrostError, r"expects List\[Bool\]"):
            run("any([1, 2])")
        with self.assertRaisesRegex(FrostError, "compatible list element"):
            run('index_of([1, 2], "one")')
        with self.assertRaisesRegex(FrostError, "compatible list element types"):
            run('let values: List[Int] = [1]\nextend(values, ["two"])')

    def test_concat_combines_text_and_copies_compatible_lists(self):
        self.assertEqual(
            run('let values: List[Int] = [1, 2]\nlet combined = concat(values, [3, 4])\nprint(combined)\nprint(values)\nprint(concat("FRO", "ST"))'),
            ["[1, 2, 3, 4]", "[1, 2]", "FROST"],
        )

    def test_concat_rejects_incompatible_values(self):
        with self.assertRaisesRegex(FrostError, "two Text values or two compatible lists"):
            run('concat("text", [1])')
        with self.assertRaisesRegex(FrostError, "compatible list element types"):
            run('concat([1], ["two"])')
        with self.assertRaisesRegex(FrostError, "2 arguments"):
            run('concat("a")')

    def test_repeat_supports_text_and_lists_without_mutating_source(self):
        self.assertEqual(
            run('let values: List[Int] = [1, 2]\nprint(repeat_value("ha", 3))\nprint(repeat_value(values, 2))\nprint(values)\nprint(repeat_value("x", 0))'),
            ["hahaha", "[1, 2, 1, 2]", "[1, 2]", ""],
        )

    def test_repeat_validates_count_type_sign_and_size(self):
        with self.assertRaisesRegex(FrostError, "count must be an Int"):
            run('repeat_value("x", true)')
        with self.assertRaisesRegex(FrostError, "count cannot be negative"):
            run('repeat_value("x", -1)')
        with self.assertRaisesRegex(FrostError, "maximum collection size"):
            run('repeat_value("xx", 60000)')
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("repeat_value(12, 2)")

    def test_static_errors_show_source_location_and_caret(self):
        source = 'score: Int = 4\nprint(scroe)'
        with self.assertRaises(FrostError) as caught:
            run(source)
        message = str(caught.exception)
        self.assertIn("<source>:2:", message)
        self.assertIn("print(scroe)", message)
        self.assertIn("^", message)
        self.assertIn("Unknown variable 'scroe'", message)

    def test_assert_checks_conditions_and_optional_messages(self):
        self.assertEqual(
            run('assert(2 + 2 == 4)\nprint("passed")'),
            ["passed"],
        )
        with self.assertRaisesRegex(FrostError, "Assertion failed: score must be positive"):
            run('score = 0\nassert(score > 0, "score must be positive")')
        with self.assertRaisesRegex(FrostError, "condition must be Bool"):
            run("assert(1)")
        with self.assertRaisesRegex(FrostError, "message must be Text"):
            run('assert(false, 123)')
        with self.assertRaisesRegex(FrostError, "expects 1 or 2 arguments"):
            run("assert(true, true, false)")

    def test_assert_does_not_evaluate_success_message(self):
        source = 'def make_message() -> Text {\n    print("message evaluated")\n    return "details"\n}\nassert(true, make_message())'
        self.assertEqual(run(source), [])

    def test_unknown_names_offer_careful_spelling_suggestions(self):
        with self.assertRaises(FrostError) as variable_error:
            run('score = 42\nprint(scroe)')
        self.assertIn("Did you mean 'score'?", str(variable_error.exception))
        with self.assertRaises(FrostError) as function_error:
            run('pritn("hello")')
        self.assertIn("Did you mean 'print'?", str(function_error.exception))
        with self.assertRaises(FrostError) as builtin_error:
            run('asert(true)')
        self.assertIn("Did you mean 'assert'?", str(builtin_error.exception))
        with self.assertRaises(FrostError) as collection_error:
            run('sroted([3, 1])')
        self.assertIn("Did you mean 'sorted'?", str(collection_error.exception))
        with self.assertRaises(FrostError) as unrelated_error:
            run('print(unknown_value)')
        self.assertNotIn("Did you mean", str(unrelated_error.exception))

    def test_check_source_accepts_filename_for_diagnostics(self):
        from prototype.frost import check_source
        with self.assertRaises(FrostError) as caught:
            check_source('print(missing)', "lesson.frost")
        self.assertIn("lesson.frost:1:", str(caught.exception))

    def test_python_friendly_assignment_declares_then_updates(self):
        self.assertEqual(
            run('score = 10\nscore = score + 5\nprint(score)\nname: Text = "FROST"\nprint(name)'),
            ["15", "FROST"],
        )

    def test_python_friendly_assignment_respects_types_and_scopes(self):
        with self.assertRaisesRegex(FrostError, "Cannot assign Text"):
            run('score: Int = 3\nscore = "three"')
        self.assertEqual(
            run('value = 2\nif true {\n    value = 8\n}\nprint(value)'),
            ["8"],
        )
        self.assertEqual(
            run('outer = 4\nif true {\n    fresh = 9\n}\nprint(outer)'),
            ["4"],
        )

    def test_def_and_elif_are_readable_aliases(self):
        self.assertEqual(
            run('def double(value: Int) -> Int {\n    return value * 2\n}\nscore = 4\nif score < 0 {\n    print("negative")\n} elif score == 4 {\n    print(double(score))\n} else {\n    print("other")\n}'),
            ["8"],
        )

    def test_is_empty_supports_text_and_lists(self):
        self.assertEqual(
            run('print(is_empty(""))\nprint(is_empty("FROST"))\nprint(is_empty([]))\nprint(is_empty([1]))'),
            ["True", "False", "True", "False"],
        )

    def test_clear_mutates_list_and_keeps_it_typed(self):
        self.assertEqual(
            run('let values: List[Int] = [1, 2, 3]\nclear(values)\nprint(values)\nprint(is_empty(values))\npush(values, 9)\nprint(values)'),
            ["[]", "True", "[9]"],
        )

    def test_is_empty_and_clear_validate_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("is_empty(42)")
        with self.assertRaisesRegex(FrostError, "expects a list"):
            run('clear("text")')
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            run("clear([], [])")

    def test_sorted_unique_first_last_take_and_drop(self):
        self.assertEqual(
            run('let values: List[Int] = [3, 1, 3, 2, 1]\nprint(sorted(values))\nprint(unique(values))\nprint(first(values))\nprint(last(values))\nprint(take(values, 3))\nprint(drop(values, 2))\nprint(take("FROST", 2))\nprint(drop("FROST", 2))'),
            ["[1, 1, 2, 3, 3]", "[3, 1, 2]", "3", "1", "[3, 1, 3]", "[3, 2, 1]", "FR", "OST"],
        )

    def test_collection_helpers_support_text_and_preserve_original_lists(self):
        self.assertEqual(
            run('let words: List[Text] = ["pear", "apple", "pear", "banana"]\nprint(sorted(words))\nprint(unique(words))\nprint(words)\nprint(first("FROST"))\nprint(last("FROST"))\nprint(take([1, 2], 8))\nprint(drop([1, 2], 8))'),
            ["[apple, banana, pear, pear]", "[pear, apple, banana]", "[pear, apple, pear, banana]", "F", "T", "[1, 2]", "[]"],
        )

    def test_collection_helpers_have_static_type_checks(self):
        with self.assertRaisesRegex(FrostError, "expects a list"):
            run('print(sorted("abc"))')
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("print(first(42))")
        with self.assertRaisesRegex(FrostError, "count must be an Int"):
            run('print(take([1, 2], "one"))')

    def test_collection_helpers_validate_inputs(self):
        with self.assertRaisesRegex(FrostError, "empty value"):
            run("first([])")
        with self.assertRaisesRegex(FrostError, "count cannot be negative"):
            run('take("FROST", -1)')
        with self.assertRaisesRegex(FrostError, "count must be an Int"):
            run('drop("FROST", "two")')
        with self.assertRaisesRegex(FrostError, "numbers or text"):
            run("sorted([true, false])")

    def test_slice_text_and_lists(self):
        self.assertEqual(
            run('print(slice("FROST", 1, 4))\nprint(slice([10, 20, 30, 40], 1, 3))\nprint(slice("FROST", 3, 99))\nprint(slice([1, 2], 2, 2))'),
            ["ROS", "[20, 30]", "ST", "[]"],
        )

    def test_slice_returns_a_copy_and_does_not_mutate_source(self):
        self.assertEqual(
            run('let values: List[Int] = [1, 2, 3]\nlet part = slice(values, 0, 2)\npush(part, 9)\nprint(values)\nprint(part)'),
            ["[1, 2, 3]", "[1, 2, 9]"],
        )

    def test_slice_validates_types_bounds_and_arity(self):
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("slice(12, 0, 1)")
        with self.assertRaisesRegex(FrostError, "start and end indexes must be Int"):
            run('slice("abc", "0", 2)')
        with self.assertRaisesRegex(FrostError, "indexes cannot be negative"):
            run('slice("abc", -1, 2)')
        with self.assertRaisesRegex(FrostError, "end cannot be less than start"):
            run('slice("abc", 2, 1)')
        with self.assertRaisesRegex(FrostError, "expects 3 arguments"):
            run('slice("abc", 1)')

    def test_slice_has_static_type_checks(self):
        with self.assertRaisesRegex(FrostError, "indexes must be Int"):
            run('slice("abc", 0, "2")')
        with self.assertRaisesRegex(FrostError, "expects text or a list"):
            run("slice(true, 0, 1)")

    def test_reverse_text_and_lists(self):
        self.assertEqual(
            run('print(reverse("FROST"))\nprint(reverse([1, 2, 3]))'),
            ["TSORF", "[3, 2, 1]"],
        )

    def test_reverse_preserves_list_type_and_rejects_invalid_values(self):
        with self.assertRaisesRegex(FrostError, "text or a list"):
            run("print(reverse(42))")
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            run('print(reverse("a", "b"))')

    def test_count_text_and_list_matches(self):
        self.assertEqual(
            run('print(count("banana", "an"))\nprint(count([1, 2, 1, 1], 1))\nprint(count([], 9))'),
            ["2", "3", "0"],
        )

    def test_count_rejects_invalid_searches(self):
        with self.assertRaisesRegex(FrostError, "empty text"):
            run('print(count("abc", ""))')
        with self.assertRaisesRegex(FrostError, "second argument"):
            run('print(count("abc", 1))')
        with self.assertRaisesRegex(FrostError, "compatible list element"):
            run('print(count([1, 2], "one"))')

    def test_upper_lower_and_trim_text_builtins(self):
        self.assertEqual(
            run('print(upper("frost"))\nprint(lower("FROST"))\nprint(trim("  frost  "))'),
            ["FROST", "frost", "frost"],
        )

    def test_explicit_value_conversions(self):
        self.assertEqual(
            run('print(to_int("42"))\nprint(to_int(-3.9))\nprint(to_float("2.5"))\nprint(to_text([1, 2]))\nprint(to_text(true))'),
            ["42", "-3", "2.5", "[1, 2]", "True"],
        )

    def test_numeric_conversions_reject_invalid_values(self):
        with self.assertRaisesRegex(FrostError, "invalid numeric text"):
            run('print(to_int("forty-two"))')
        with self.assertRaisesRegex(FrostError, "must be finite"):
            run('print(to_float("nan"))')
        with self.assertRaisesRegex(FrostError, "expects a number or Text"):
            run("print(to_int(true))")
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            run("print(to_float(1, 2))")

    def test_numeric_conversion_boundaries_and_whitespace(self):
        self.assertEqual(
            run('print(to_int("  +42  "))\nprint(to_int(-4.8))\nprint(to_float("  .25  "))'),
            ["42", "-4", "0.25"],
        )
        with self.assertRaisesRegex(FrostError, "invalid numeric text"):
            run('print(to_int("4.2"))')
        with self.assertRaisesRegex(FrostError, "outside the signed 64-bit range"):
            run('print(to_int("999999999999999999999"))')
        with self.assertRaisesRegex(FrostError, "must be finite"):
            run('print(to_float("1e999"))')

    def test_value_conversions_have_static_result_types(self):
        source = 'let whole: Int = to_int("12")\nlet decimal: Float = to_float(whole)\nlet label: Text = to_text(decimal)\nprint(label)'
        self.assertEqual(run(source), ["12.0"])
        with self.assertRaisesRegex(FrostError, "expects a number or Text"):
            run("print(to_float([1, 2]))")

    def test_case_and_trim_builtins_reject_non_text(self):
        with self.assertRaisesRegex(FrostError, "expects a Text argument"):
            run("print(upper(123))")

    def test_split_and_join_text_builtins(self):
        self.assertEqual(
            run('let words = split("one,two,three", ",")\nprint(len(words))\nprint(join(words, " / "))\nprint(join([], ","))'),
            ["3", "one / two / three", ""],
        )

    def test_split_and_join_validate_arguments(self):
        with self.assertRaisesRegex(FrostError, "separator cannot be empty"):
            run('print(split("abc", ""))')
        with self.assertRaisesRegex(FrostError, r"List\[Text\]"):
            run('print(join([1, 2], ","))')

    def test_text_prefix_suffix_and_replace_builtins(self):
        self.assertEqual(
            run('print(starts_with("FROST language", "FROST"))\nprint(ends_with("FROST language", "language"))\nprint(ends_with("FROST", "ice"))\nprint(replace("ice ice", "ice", "snow"))'),
            ["True", "True", "False", "snow snow"],
        )

    def test_text_builtins_reject_wrong_types_and_arity(self):
        with self.assertRaisesRegex(FrostError, "expects Text arguments"):
            run('print(starts_with("text", 2))')
        with self.assertRaisesRegex(FrostError, "expects 3 arguments"):
            run('print(replace("a", "a"))')

    def test_contains_searches_text_and_lists(self):
        self.assertEqual(
            run('print(contains("FROST language", "language"))\nprint(contains("FROST", "ice"))\nprint(contains([2, 4, 6], 4))\nprint(contains([2, 4, 6], 5))\nprint(contains([], 5))'),
            ["True", "False", "True", "False", "False"],
        )

    def test_contains_rejects_invalid_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects 2 arguments"):
            run('print(contains("text"))')
        with self.assertRaisesRegex(FrostError, "expects Text or a list"):
            run("print(contains(42, 2))")
        with self.assertRaisesRegex(FrostError, "second argument"):
            run('print(contains("text", 2))')
        with self.assertRaisesRegex(FrostError, "list element"):
            run('print(contains([1, 2], "two"))')

    def test_floor_and_ceil_builtins(self):
        source = chr(10).join(["print(floor(2.9))", "print(floor(-2.1))", "print(ceil(2.1))", "print(ceil(-2.9))", "print(floor(4))", "print(ceil(4))"])
        self.assertEqual(run(source), ["2", "-3", "3", "-2", "4", "4"])

    def test_floor_and_ceil_reject_invalid_arguments(self):
        for source in ("print(floor())", "print(ceil(1, 2))", "print(floor(true))", 'print(ceil("2"))'):
            with self.subTest(source=source):
                with self.assertRaises(FrostError):
                    run(source)
        with self.assertRaisesRegex(FrostError, "finite number"):
            run("print(floor(1e308 * 1e308))")

    def test_round_builtin_uses_half_away_from_zero(self):
        source = chr(10).join(["print(round(2.4))", "print(round(2.5))", "print(round(2.6))", "print(round(-2.4))", "print(round(-2.5))", "print(round(-2.6))", "print(round(4))"])
        self.assertEqual(run(source), ["2", "3", "3", "-2", "-3", "-3", "4"])

    def test_round_rejects_invalid_arguments_and_overflow(self):
        for source in ("print(round())", "print(round(1, 2))", "print(round(true))", 'print(round("2"))'):
            with self.subTest(source=source):
                with self.assertRaises(FrostError):
                    run(source)
        with self.assertRaisesRegex(FrostError, "finite number"):
            run("print(round(1e308 * 1e308))")

    def test_sign_builtin(self):
        source = chr(10).join(["print(sign(-9))", "print(sign(-0.25))", "print(sign(0))", "print(sign(0.0))", "print(sign(0.25))", "print(sign(9))"])
        self.assertEqual(run(source), ["-1", "-1", "0", "0", "1", "1"])

    def test_sign_rejects_invalid_arguments_and_nan(self):
        for source in ("print(sign())", "print(sign(1, 2))", "print(sign(true))", 'print(sign("2"))', "print(sign(1e308 * 1e308 - 1e308 * 1e308))"):
            with self.subTest(source=source):
                with self.assertRaises(FrostError):
                    run(source)

    def test_sqrt_builtin(self):
        self.assertEqual(run("print(sqrt(9))\nprint(sqrt(2.25))\nprint(sqrt(0))"), ["3.0", "1.5", "0.0"])

    def test_sqrt_rejects_invalid_arguments(self):
        with self.assertRaisesRegex(FrostError, "expects 1 argument"):
            run("print(sqrt(1, 2))")
        with self.assertRaisesRegex(FrostError, "expects a number"):
            run('print(sqrt("nine"))')
        with self.assertRaisesRegex(FrostError, "non-negative"):
            run("print(sqrt(-1))")

    def test_clamp_builtin(self):
        self.assertEqual(run('print(clamp(12, 0, 10))\nprint(clamp(-2, 0, 10))\nprint(clamp(4, 0, 10))'), ['10', '0', '4'])

    def test_clamp_preserves_numeric_behavior(self):
        self.assertEqual(run('print(clamp(1.5, 0, 1))\nprint(clamp(-1.5, -1, 1))'), ['1', '-1'])

    def test_clamp_handles_equal_bounds_and_mixed_numeric_types(self):
        self.assertEqual(
            run('print(clamp(99, 4, 4))\nprint(clamp(1.5, 0, 2))\nprint(clamp(-1, -2.5, 2))'),
            ["4", "1.5", "-1"],
        )

    def test_clamp_rejects_invalid_arguments(self):
        with self.assertRaisesRegex(FrostError, 'expects 3 arguments'):
            run('print(clamp(1, 0))')
        with self.assertRaisesRegex(FrostError, 'numeric arguments'):
            run('print(clamp(1, false, 3))')
        with self.assertRaisesRegex(FrostError, 'lower bound'):
            run('print(clamp(2, 5, 1))')


    def test_sum_checks_signed_64_bit_integer_overflow(self):
        with self.assertRaisesRegex(FrostError, "Int overflow"):
            run("print(sum([9223372036854775807, 1]))")
        with self.assertRaisesRegex(FrostError, "Int overflow"):
            run("print(sum([-9223372036854775808, -1]))")

    def test_sum_preserves_float_results_and_rejects_boolean_values(self):
        self.assertEqual(run("print(sum([1, 2.5, 3]))"), ["6.5"])
        with self.assertRaisesRegex(FrostError, "List elements must have compatible types"):
            run("print(sum([1, true]))")

    def test_average_rejects_empty_and_non_numeric_lists(self):
        with self.assertRaisesRegex(FrostError, "cannot average an empty list"):
            run("print(average([]))")
        with self.assertRaisesRegex(FrostError, "List elements must have compatible types"):
            run('print(average([1, "two"]))')



    def test_all_reference_examples_execute(self):
        examples_dir = Path(__file__).resolve().parents[1] / "examples"
        for source_path in sorted(examples_dir.glob("*.frost")):
            with self.subTest(example=source_path.name):
                source = source_path.read_text(encoding="utf-8")
                run(source, filename=str(source_path))

if __name__ == "__main__":
    unittest.main()
