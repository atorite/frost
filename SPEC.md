# FROST Language Specification (Draft 0.3)

This is an experimental language proposal. Implemented behavior is identified separately from planned design.

## 1. Goals

FROST aims to combine:
- **Performance:** efficient native compilation, predictable costs, and measured optimization.
- **Safety:** memory-safe defaults enforced by compile-time rules.
- **Simplicity:** approachable syntax, clear diagnostics, and explicit behavior.

No speed or safety superiority claim is made without reproducible evidence.

## 2. Source and statements

- Source files use UTF-8 and the `.frost` extension.
- Newlines or semicolons separate statements.
- `#` starts a line comment.
- Identifiers begin with a letter or underscore and continue with letters, digits, or underscores.

## 3. Implemented prototype subset

The reference interpreter currently supports:
- `let name = expression` declarations.
- `print(expression)`.
- Integer and decimal literals, text literals, parentheses, unary signs, and `+ - * /`.
- Named functions with positional parameters, function calls, and `return`.
- Function-local declarations and read access to outer/global variables.
- Newline/semicolon separators and comments.

Example:

```frost
fn greet(name) {
    return "Hello, " + name
}

let greeting = greet("World")
print(greeting)
```

The prototype has no static type checker yet. It is a reference interpreter, not a native compiler.

## 4. Planned syntax and features

Not yet implemented:
- Static types and type inference.
- `if`, loops, pattern matching, and structured error handling.
- Modules, imports, and package management.
- Collections and user-defined data types.
- Native code generation, optimization, and debugging information.

## 5. Type-system direction

The intended type system should catch invalid operations before execution, infer obvious local types, and provide clear diagnostics. The detailed proposal lives in [TYPE_SYSTEM.md](TYPE_SYSTEM.md).

## 6. Memory-safety direction

Memory safety is a design goal, not a completed feature. The ownership and borrowing proposal is documented in [MEMORY_MODEL.md](MEMORY_MODEL.md). It must be enforced by the compiler and validated with compile-fail tests before being called implemented.

## 7. Compiler direction

The planned compiler pipeline is described in [ARCHITECTURE.md](ARCHITECTURE.md). The reference interpreter is used to validate syntax and semantics while the compiler is designed.

## 8. Compatibility

FROST is experimental. Syntax and semantics may change without compatibility guarantees before a stable 1.0 release.
