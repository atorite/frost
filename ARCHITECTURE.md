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

## Strategy
Build and test the frontend first. Stabilize type and memory semantics before choosing and integrating a native backend. Avoid a custom machine-code backend until there is a demonstrated need.

## Status
Proposal only. The repository currently contains a Python reference interpreter, not this compiler pipeline.
