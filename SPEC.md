# FROST Language Specification (Draft 0.2)

This document describes the experimental design. It is a proposal, not a promise that every feature is implemented. Changes may be made as implementation and tests reveal problems.

## 1. Design goals

FROST is being designed around three priorities:

1. **Speed:** aim for efficient native code, predictable runtime costs, and optimization that can be measured with reproducible benchmarks.
2. **Safety:** make memory-safe behavior the default and require explicit, tightly controlled boundaries for operations that cannot be proven safe.
3. **Simplicity:** keep everyday syntax and diagnostics understandable without hiding important costs or behavior.

These goals must be achieved together. FROST makes no claim to outperform established languages until fair benchmarks and independent testing support it.

## 2. Source files and statements

- Source files use the `.frost` extension.
- UTF-8 is the intended source encoding.
- Statements may be separated by newlines or semicolons.
- A hash (`#`) begins a comment that continues to the end of the line.

## 3. Current prototype syntax

The reference interpreter currently supports variable declarations, printing, numeric and text literals, parentheses, unary numeric signs, and arithmetic.

```frost
# A small FROST program
let base = 6
let answer = (base * 7) + 1
print(answer)
```

A semicolon may separate statements:

```frost
let width = 4; let height = 3
print(width * height)
```

## 4. Planned language features

The following are design goals, not implemented prototype features:

- Functions and modules.
- Static types with useful type inference.
- Structured error handling.
- Collections and user-defined data types.
- A compiler capable of generating efficient native code.
- A clear foreign-function interface for interoperability.

## 5. Memory-safety direction

Memory safety is a core goal, not a completed feature. The design will investigate ownership, borrowing, lifetimes, and safe abstractions. The final rules must be understandable, enforceable by the compiler, and covered by tests.

The design should favor safe defaults, explicit mutability, and compile-time checks where practical. Any unsafe escape hatch, if one is ever supported, must be explicit, narrow, auditable, and clearly documented.

## 6. Performance and compilation strategy

The reference interpreter exists to test syntax and semantics quickly. It is not the final execution model. A native compiler is a later milestone, after core semantics and the type system are stable.

Performance work must use repeatable benchmarks, include compilation and runtime costs where relevant, and compare equivalent workloads under documented conditions.

## 7. Compatibility and stability

FROST is experimental. Syntax, behavior, and tooling may change without compatibility guarantees.
