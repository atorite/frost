# FROST Language Specification (Draft 0.4)

This is an experimental language proposal. Implemented behavior is identified separately from planned design.

## Goals
FROST aims to combine high performance, memory-safe defaults, and approachable syntax. No claim of speed or safety superiority is made without reproducible evidence.

## Source and statements
- UTF-8 source files use the .frost extension.
- Newlines or semicolons separate statements.
- # begins a line comment.
- Identifiers begin with a letter or underscore.

## Implemented prototype subset
The reference interpreter supports variable declarations (let), reassignment (set), printing, integer and decimal literals, text and Boolean literals, parentheses, unary numeric signs and not, arithmetic, comparisons, Boolean and/or, if/else if/else, bounded while loops, named functions, positional parameters, function calls (including standalone call statements), return values, local declarations, and reading or assigning outer variables.

Example:

    fn greet(name) {
        return "Hello, " + name
    }

    let greeting = greet("World")
    print(greeting)

Boolean conditions must evaluate to true or false; FROST does not use truthiness. The and/or operators short-circuit. The reference interpreter limits each loop to 100,000 iterations and function-call nesting to 200 levels to bound runaway execution.

The prototype has an initial conservative, inference-based static checker. It catches several invalid operations before execution, but function parameter and return types are not yet fully checked. Explicit annotations are not implemented, and this is not a native compiler.

## Planned features
Static types, collections, modules, structured errors, native compilation, optimization, debugging support, and a standard library are not yet implemented.

## Type and memory design
See TYPE_SYSTEM.md and MEMORY_MODEL.md. These are design proposals, not implemented guarantees.

## Compiler direction
See ARCHITECTURE.md for the proposed compiler pipeline.

## Compatibility
FROST is experimental. Syntax and semantics may change before a stable 1.0 release.
