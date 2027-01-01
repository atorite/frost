# FROST Roadmap

This roadmap is a plan, not a claim that the listed features already exist.

## Milestone 0 — Project foundation
- [x] Create the public repository.
- [x] Write the initial project overview.
- [x] Draft the language specification.
- [ ] Choose and review an open-source license.
- [ ] Establish contribution and release policies.

## Milestone 1 — FROST 0.1 reference prototype
- [x] Lexer and parser for the first syntax subset.
- [x] Variables, literals, arithmetic, and print.
- [x] Beginner-friendly implicit assignment syntax, optional type annotations, def/elif aliases, while retaining explicit let/set/fn/else-if forms.
- [x] A first-program tutorial example without removing typed or advanced features.
- [x] Initial syntax and runtime error reporting.
- [x] Automated tests and runnable examples.
- [x] Document exactly what is and is not implemented.

## Milestone 2 — Core language
- [x] Named functions, positional parameters, expression and standalone calls, return values, local scopes, and bounded recursion in the reference interpreter.
- [x] Initial conservative inference-based static checker for primitive expressions, conditions, operators, and reassignment.
- [x] Optional variable annotations and typed function parameters/returns with argument and return checks.
- [x] Checked signed 64-bit Int semantics in the reference runtime and guarded native arithmetic.
- [x] Infer obvious unannotated function return types, including Unit for no-return functions.
- [x] Infer unannotated function return types through local bindings and nested control-flow blocks.
- [ ] Parameter inference, richer control-flow analysis, and advanced type features.
- [x] Boolean values, comparisons, short-circuit logic, conditional branches, reassignment, bounded while loops, and break/continue in the reference interpreter.
- [x] Homogeneous generic lists, indexing, and assert/len/concat/repeat_value/is_empty/clear/push/insert/pop/remove_at/extend/range/contains/index_of/any/all/sorted/unique/first/last/take/drop built-ins.
- [x] Reference-interpreter Text helpers: `sorted`, `unique`, `first`, `last`, `take`, `drop`, `slice`, `reverse`, `count`, `starts_with`, `ends_with`, `replace`, `upper`, `lower`, `trim`, `split`, `join`, `sum`, and `average`.
- [x] Shared numeric built-ins: `abs`, `min`, `max`, `clamp`, and `lerp`, with static argument checks.
- [x] For-in iteration over lists, text, and bounded ranges.
- [ ] Maps, sets, and richer collection operations. (A first text/list `slice` helper is implemented; general slice syntax remains planned.)
- [x] Initial reference-interpreter modules with relative imports, nested loading, import-once behavior, and cycle detection.
- [ ] Namespaced exports, package resolution, and native module linking.
- [ ] Consistent diagnostics.

## Milestone 3 — Memory safety
- [ ] Review and stabilize the ownership/borrowing proposal in MEMORY_MODEL.md.
- [ ] Specify ownership and borrowing rules.
- [ ] Enforce safety rules in the compiler.
- [ ] Add compile-fail tests for invalid programs.
- [ ] Document safe interoperability boundaries.

## Milestone 4 — Compiler
- [x] First immutable backend-neutral IR for the current parser subset, with regression tests.
- [x] Add an initial immutable IR optimizer for safe constant folding, short-circuit identity simplification, and recursive control-flow simplification.
- [ ] Carry source spans and resolved symbol/type information through IR.
- [x] Add read-only IR metrics, direct function call-graph inspection, and recursive strongly connected component detection.
- [x] Expose IR metrics and call-graph reports through the compiler CLI.
- [x] Add deterministic human-readable IR inspection through the compiler CLI.
- [x] Route native C expression and statement code generation through optimized IR (the existing static checker still validates parser AST).
- [x] Initial semantics-preserving constant folding and dead-branch simplification.
- [ ] Broader optimization pipeline, profiling, and benchmark-driven tuning.
- [x] Experimental C11 backend for the explicitly typed numeric/Boolean subset, including range-based for-in loops and native `abs`, `min`, `max`, and `clamp` helpers.
- [x] Emit generated C source independently of invoking a native compiler.
- [ ] Complete native backend covering the full language.
- [ ] Debug information and profiling support.
- [x] Initial interpreter-versus-native benchmark harness with output equivalence checks.
- [x] Lexer/parser throughput microbenchmark for generated source files.
- [x] Separate benchmark for lexing, parsing, static checking, IR lowering, and optimization.
- [x] Separate native IR/C generation, external C compilation, and native runtime measurements with interpreter output verification.
- [ ] Reproducible benchmarks against established external language baselines.

## Milestone 5 — Ecosystem
- [x] Minimal project generator (`frost new`) for runnable starter projects.
- [x] Document the single-language, multi-target architecture.
- [ ] Expand the shared built-in set into a documented standard library.
- [ ] Package manager.
- [ ] Formatter and language server.
- [ ] Documentation website.
- [ ] Platform support matrix and release builds.

## Performance principles
- Measure lexing, parsing, type checking, compilation, and runtime separately.
- Record machine, operating system, toolchain, flags, input size, warm-up, and repetitions.
- Compare identical workloads and verify identical output.
- Do not claim "fastest" without fair, repeatable benchmarks.
- Do not call a feature complete until it has tests and documentation.
- Prioritize correctness and safety before aggressive optimization.
- Keep the project free to use and open to community review.
