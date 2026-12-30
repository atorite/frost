# FROST Roadmap

This roadmap is a plan, not a claim that the listed features already exist.

## Milestone 0 — Project foundation
- [x] Create the public repository.
- [x] Write the initial project overview.
- [x] Draft the language specification.
- [ ] Choose and review an open-source license.
- [ ] Establish contribution and release policies.

## Milestone 1 — FROST 0.1 reference prototype
- [ ] Lexer and parser for the first syntax subset.
- [ ] Variables, literals, arithmetic, and print.
- [ ] Helpful syntax and runtime errors.
- [ ] Automated tests and runnable examples.
- [ ] Document exactly what is and is not implemented.

## Milestone 2 — Core language
- [ ] Functions and return values.
- [ ] Static type system.
- [ ] Control flow and collections.
- [ ] Modules and imports.
- [ ] Consistent diagnostics.

## Milestone 3 — Memory safety
- [ ] Specify ownership and borrowing rules.
- [ ] Enforce safety rules in the compiler.
- [ ] Add compile-fail tests for invalid programs.
- [ ] Document safe interoperability boundaries.

## Milestone 4 — Compiler
- [ ] Intermediate representation.
- [ ] Optimization pipeline.
- [ ] Native code generation.
- [ ] Debug information and profiling support.
- [ ] Reproducible benchmarks against established baselines.

## Milestone 5 — Ecosystem
- [ ] Standard library.
- [ ] Package manager.
- [ ] Formatter and language server.
- [ ] Documentation website.
- [ ] Platform support matrix and release builds.

## Principles
- Do not claim "fastest" without fair, repeatable benchmarks.
- Do not call a feature complete until it has tests and documentation.
- Prioritize correctness and safety before aggressive optimization.
- Keep the project free to use and open to community review.
