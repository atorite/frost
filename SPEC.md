# FROST Language Specification (Draft 0.3)

This is an experimental language proposal. Implemented behavior is identified separately from planned design.

## Goals
FROST aims to combine high performance, memory-safe defaults, and approachable syntax. No claim of speed or safety superiority is made without reproducible evidence.

## Source and statements
- UTF-8 source files use the .frost extension.
- Newlines or semicolons separate statements.
- # begins a line comment.
- Identifiers begin with a letter or underscore.

## Implemented prototype subset
The reference interpreter supports variable declarations, printing, integer and decimal literals, text literals, parentheses, unary numeric signs, arithmetic, named functions, positional parameters, function calls (including standalone call statements), return values, local declarations, and reading outer/global variables.

Example:

    fn greet(name) {
        return "Hello, " + name
    }

    let greeting = greet("World")
    print(greeting)

The prototype has no static type checker yet and is not a native compiler.

## Planned features
Static types, control flow, collections, modules, structured errors, native compilation, optimization, debugging support, and a standard library are not yet implemented.

## Type and memory design
See TYPE_SYSTEM.md and MEMORY_MODEL.md. These are design proposals, not implemented guarantees.

## Compiler direction
See ARCHITECTURE.md for the proposed compiler pipeline.

## Compatibility
FROST is experimental. Syntax and semantics may change before a stable 1.0 release.
