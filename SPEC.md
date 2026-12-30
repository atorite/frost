# FROST Language Specification (Draft 0.1)

This document describes the initial experimental design. It is a proposal, not a promise that every feature is implemented. Changes may be made as the prototype and tests reveal problems.

## 1. Design goals

1. Strong memory safety by default.
2. High performance without requiring a garbage collector for every program.
3. A readable, consistent syntax.
4. General-purpose programming.
5. A toolchain designed to support multiple platforms.

Performance and safety must be validated through implementation and tests. FROST makes no claim to be faster than existing languages at this stage.

## 2. Source files

- Source files use the `.frost` extension.
- UTF-8 is the intended source encoding.
- A program is made of statements separated by newlines or semicolons.

## 3. Initial syntax proposal

A future version is intended to support modules, functions, explicit types, and structured error handling.

```frost
fn greet(name: Text) -> Text {
    return "Hello, " + name
}

fn main() {
    let message = greet("World")
    print(message)
}
```

The example above illustrates the intended direction. The 0.1 prototype supports only a smaller subset; see the implementation notes below.

## 4. Initial values and expressions

The first prototype is designed around:
- Integer and decimal numeric literals.
- Text literals in double quotes.
- Variables declared with `let`.
- Parenthesized expressions.
- Arithmetic operators: `+`, `-`, `*`, and `/`.
- A `print(...)` statement.

The prototype's initial arithmetic is dynamically evaluated for experimentation. Static typing and precise numeric rules are not finalized.

## 5. Memory-safety direction

Memory safety is a core goal, not a completed feature. The design will investigate ownership, borrowing, lifetimes, and safe abstractions. The final rules must be understandable, enforceable by the compiler, and covered by tests.

Unsafe operations, if ever supported, should be explicit, narrow, and clearly documented.

## 6. Compilation strategy

The first milestone uses a reference interpreter to test syntax and behavior quickly. This is not the final execution model. A later compiler may target native machine code and WebAssembly after the language semantics are stable.

## 7. Compatibility and stability

FROST 0.1 is experimental. Syntax, behavior, and tooling may change without compatibility guarantees.
