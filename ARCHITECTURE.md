# FROST Compiler Architecture

## Intended pipeline
1. Source loading and source-span tracking.
2. Lexing into tokens that retain line, column, and exact character offsets.
3. Parsing into an abstract syntax tree.
4. Name resolution and duplicate/unknown-name diagnostics.
5. Static type checking and local type inference.
6. Memory-safety analysis: ownership, borrowing, mutability, and lifetimes.
7. Lowering into a backend-neutral intermediate representation.
8. Semantics-preserving optimization.
9. Native code generation through a selected backend.
10. Linking, debug information, and actionable diagnostics.

## Constraints
- Each compiler phase has explicit input/output contracts.
- Source locations survive lowering through half-open spans on immutable IR nodes; resolved symbol IDs and fully attached static types remain future IR work.
- Safety checks cannot be disabled by optimization flags.
- Debug and release builds preserve the same language semantics.
- The interpreter and compiler share conformance tests.
- Backend choice does not alter source syntax.

## Implemented IR foundation
- Entry point: prototype/ir.py
- `parse_to_ir(source)` parses and statically checks source before lowering.
- The immutable IR separates expressions, statements, function parameters, and functions from parser tuple nodes.
- IR operations currently cover the full existing parser statement/expression subset, including functions, calls, lists, indexing, branches, and loops.
- The experimental C backend now consumes optimized immutable IR nodes directly. The parser AST is used for static validation and lowering, then discarded; C expression and statement emission traverses IR. Parsing and type checking each run once per native compile.
- prototype/ir_optimizer.py provides immutable IR constant folding, Boolean short-circuit folding and identity simplification, recursive lexical-block optimization, constant-branch simplification, and constant-false loop removal. It deliberately leaves division-by-zero and overflowing integer expressions unfolded.
- prototype/ir_analysis.py reports structural metrics, direct call edges, and deterministic strongly connected components for direct and mutual recursion; the compiler CLI includes recursive groups in call-graph reports.
- Parser nodes now retain half-open source spans in a side table without changing the public tuple-AST shape. Lowering transfers those spans into immutable IR expression and statement nodes, preserving source locations for later diagnostics and tooling.
- Lexer tokens retain exact half-open character offsets (`start`, `end`) alongside line and column. `SourceMap` translates offsets into one-based line/column locations and extracts source lines. `format_diagnostic` renders source excerpts with a caret, and lexer errors use this renderer. The parser AST still discards positions, so statement/expression spans, resolved symbol IDs, and fully attached static types remain future IR work.

## Native evaluation-order safety

FROST expressions are evaluated left-to-right. C does not guarantee left-to-right
evaluation for ordinary binary operands or function arguments. Until the native
backend lowers effectful expressions into explicitly sequenced instructions, it
rejects expressions that place multiple user-function calls in such sibling
positions. Short-circuit `and` / `or` retain their left-to-right, conditional
evaluation. This is a deliberate compile-time restriction rather than silently
allowing native programs to reorder multiple user-function calls.

## Current experimental backend
The repository includes a small constant-folding pass and a C11 code generator/command-line driver:
- Entry point: prototype/compiler.py
- Generator: prototype/c_backend.py
- Invocation: python -m prototype.compiler program.frost -o program
- The tool requires a local C compiler such as GCC or Clang.
- The optimizer folds safe constant expressions, simplifies constant branches, and removes constant-false loops while preserving lexical scopes.
- The current native subset supports explicitly typed Int, Float, Bool, and basic immutable Text values. Text support includes literals, variables, typed function parameters and returns, printing, value-based comparisons, concatenation, Unicode-aware indexing and iteration, code-point length, substring search, prefix/suffix checks, index lookup, occurrence counting, emptiness checks, and bounded repetition. It also supports arithmetic, if/else, while loops, range-based loops, Unicode-code-point iteration over Text, break/continue, and checked numeric built-ins.
- Native `to_text` supports Int, Bool, and Text values; Float conversion is deliberately rejected until shortest-round-trip formatting can match the reference interpreter. Lists, general collection iteration, and modules are not yet supported. Native Text concatenation, single-code-point indexing, and Text iteration use a tracked allocation pool that is freed at program exit; Text iteration allocates a distinct five-byte buffer for each code point so a character saved from an earlier iteration remains unchanged; len(Text) counts Unicode code points, matching the reference interpreter. Text contains, starts_with, and ends_with use UTF-8 byte comparisons, preserving exact Unicode substring matching. Text repetition rejects negative counts and bounds the result to 100,000 Unicode code points. Text index_of returns a Unicode code-point index or -1 when the substring is absent. Text count counts non-overlapping substring occurrences and rejects an empty search value. Native Int operations use checked arithmetic helpers; floating division checks for division by zero. Range iteration uses saturating internal stepping at signed 64-bit boundaries, avoiding overflow when the next value is already beyond the exclusive stop.
- Code generation runs parse → static validation → IR lowering → IR optimization → C emission. Native builds default to the C compiler's `-O3` optimization level; the CLI allows selecting another supported level. The optional `--native-cpu` switch adds `-march=native` for CPU-specific tuning, at the cost of binary portability.

This is an experimental FROST-to-C compiler path, not yet a mature optimizing compiler or a direct machine-code backend.

## Strategy
Keep the reference interpreter as the semantic baseline. Make the backend consume the IR before expanding native language coverage. Expand native support only alongside shared tests, and stabilize memory and type rules before performance claims. Avoid a custom machine-code backend until there is a demonstrated need.

## Status
A first immutable, backend-neutral IR lowering layer, an immutable optimizer, and an IR-consuming typed numeric C backend are implemented. Source maps, resolved symbol/type metadata, ownership analysis, broader optimization, and the full compiler pipeline remain future work.
