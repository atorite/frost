# FROST Compiler Architecture (Proposal)

## Intended pipeline
1. Source loading and source-span tracking.
2. Lexing into tokens.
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
- Source locations survive lowering.
- Safety checks cannot be disabled by optimization flags.
- Debug and release builds preserve the same language semantics.
- The interpreter and compiler share conformance tests.
- Backend choice does not alter source syntax.

## Current experimental backend
The repository now includes a small constant-folding pass and a C11 code generator/command-line driver:
- Entry point: prototype/compiler.py
- Generator: prototype/c_backend.py
- Invocation: python -m prototype.compiler program.frost -o program
- The tool requires a local C compiler such as GCC or Clang.
- The optimizer folds safe constant expressions, simplifies constant branches, and removes constant-false loops while preserving lexical scopes.
- The current native subset is limited to explicitly typed numeric/Boolean functions and variables, arithmetic, comparisons, if/else, while loops, range-based for-in loops, break/continue, and basic printing.
- Native Int operations enable signed-overflow traps; floating division checks for division by zero.
- Text, lists, for-in loops, modules, and a backend-neutral IR are not supported by this first backend.

This is an experimental FROST-to-C compiler path, not yet a mature optimizing compiler or a direct machine-code backend.

## Strategy
Keep the reference interpreter as the semantic baseline. Expand the native backend only alongside shared tests, and stabilize memory and type rules before performance claims. Avoid a custom machine-code backend until there is a demonstrated need.

## Status
The full pipeline above remains a proposal. A small typed numeric C backend is implemented and tested; the broader compiler architecture, ownership analysis, IR, and optimization stages remain future work.
