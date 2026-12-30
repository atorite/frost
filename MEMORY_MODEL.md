# FROST Memory-Safety Model (Design Proposal)

This document describes intended guarantees, not current implementation.

## Desired defaults
- Safe code is the default.
- References cannot outlive the data they refer to.
- Mutable access is exclusive while active.
- Shared references cannot mutate the referenced value.
- Ownership and resource cleanup are predictable.
- Any unsafe escape hatch is explicit, narrow, and auditable.

## Ownership direction
Each owned value has one clear owner. Ownership can transfer to another binding or function. After a move, the previous binding cannot be used unless the type has a defined safe copy operation.

## Borrowing direction
The proposed baseline permits multiple shared borrows or one exclusive mutable borrow. A borrow cannot outlive its owner. References cannot be fabricated from arbitrary integers or invalid memory.

## Mutability
Bindings should be immutable by default. Mutation requires an explicit declaration and compiler checking. Interior mutability, if introduced, must use safe abstractions with documented synchronization rules.

## Unsafe boundary
If low-level unsafe operations are eventually required, they must be explicit, small in scope, documented with invariants, and unable to silently disable checks in surrounding safe code.

## Validation required
Before FROST can claim memory safety, it needs a formal ownership/borrowing specification, compile-fail tests for invalid aliases and lifetimes, resource-behavior tests, parser/compiler fuzzing, and independent security review.

The current Python interpreter does not implement ownership, borrowing, or static memory-safety checks.
