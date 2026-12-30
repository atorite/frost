# FROST Type System (Design Proposal + Prototype Status)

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
Bool, Int, Float, Text, Unit, List<T>, and Option<T>, followed later by function and richer generic types. The prototype now defines Int as a checked signed 64-bit integer. The final language still needs a formal decision on overflow behavior across all backends; Float precision/edge behavior and text indexing semantics also remain open.

## Proposed syntax

    let count: Int = 12
    let label: Text = "FROST"

    fn double(value: Int) -> Int {
        return value * 2
    }

The reference prototype supports homogeneous list literals, List<T> annotations, indexing, and len/push built-ins. It rejects incompatible list element types and invalid index types. The reference prototype has a conservative checker in prototype/typecheck.py. Return-type inference follows sequential local declarations and assignments, including declarations inside branch and loop bodies, so functions that return a local binding can expose a useful inferred type. It infers primitive types from literals and expressions, checks arithmetic and comparison operands, validates Boolean conditions, checks known function names and arity, checks reassignment compatibility, validates annotated function arguments and returns, and verifies that typed non-Unit functions return on every path. Unannotated function parameters remain Unknown; return types are inferred when the checker can prove a consistent result, including Unit for functions with no return value. This is still an early checker—not the complete static type system described above.

## Required checks
The prototype currently checks the subset it can prove. The full compiler must eventually ensure every expression has a known type; operators accept documented types; calls match parameter and return types; all return paths satisfy the declared return type; mutability follows one consistent rule; and numeric overflow behavior is explicit.

## Open design work
Specify numeric widths, overflow behavior, generic constraints, interfaces/traits, and the exact boundary for inference before stabilization.
