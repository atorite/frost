# FROST Type System (Design Proposal)

## Goals
Catch invalid programs before execution while keeping common code concise. The intended system is statically checked and predictable.

## Principles
- Static checking by default.
- Infer straightforward local types from initializers and expressions.
- Require explicit parameter and return types for stable public APIs.
- No implicit lossy numeric conversions.
- No implicit truthiness: conditions must be Boolean.
- Represent absence explicitly rather than allowing surprise null values.
- Diagnostics identify expected type, actual type, and source location.

## Candidate core types
Bool, Int, Float, Text, Unit, and Option<T>, followed later by function and generic types. Exact integer widths, overflow rules, floating-point behavior, and text indexing semantics remain open decisions.

## Proposed syntax

    let count: Int = 12
    let label: Text = "FROST"

    fn double(value: Int) -> Int {
        return value * 2
    }

This syntax is not implemented in the current interpreter.

## Required checks
Every expression has a known type; operators accept documented types; calls match arity and parameter types; all return paths satisfy the declared return type; mutability follows one consistent rule; numeric overflow behavior is explicit.

## Open design work
Specify numeric widths, overflow behavior, generic constraints, interfaces/traits, and the exact boundary for inference before stabilization.
