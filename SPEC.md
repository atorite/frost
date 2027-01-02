# FROST Language Specification (Draft 0.8)

This is an experimental language proposal. Implemented behavior is identified separately from planned design.

## Goals
FROST aims to combine high performance, memory-safe defaults, and approachable syntax. No claim of speed or safety superiority is made without reproducible evidence.

## Source and statements
- UTF-8 source files use the .frost extension.
- Newlines or semicolons separate statements.
- # begins a line comment.
- Identifiers begin with a letter or underscore.

## Implemented prototype subset
The reference interpreter supports typed and inferred variable declarations (let or implicit first-assignment declaration), typed function parameters and return types, reassignment (set), printing, checked signed 64-bit integer and decimal literals, text and Boolean literals, parentheses, unary numeric signs and not, arithmetic, comparisons, Boolean and/or, if/elif/else (elif and else if spellings), bounded while and for-in loops with break/continue, list literals and indexing, List<T> annotations, assert/range/len/concat/repeat_value/is_empty/clear/push/insert/pop/remove_at/extend/contains/index_of/any/all/sorted/unique/first/last/take/drop/slice/reverse/count/starts_with/ends_with/replace/upper/lower/trim/split/join/sum/average/abs/min/max/clamp/lerp built-ins, named functions (fn or def spelling), positional parameters, function calls (including standalone call statements), return values, local declarations, and reading or assigning outer variables.

Example:

    fn greet(name) {
        return "Hello, " + name
    }

    let greeting = greet("World")
    print(greeting)

`assert(condition)` requires a Boolean condition and stops execution with an assertion error when it is false. `assert(condition, message)` also accepts a Text message; that message is evaluated only when the condition fails. `print()` writes a blank line. `print(value1, value2, ...)` evaluates each argument once from left to right and writes formatted values separated by one space, followed by a newline; a trailing comma is allowed. Boolean conditions must evaluate to true or false; FROST does not use truthiness. The and/or operators short-circuit. Int uses a checked signed 64-bit range; arithmetic overflow is reported instead of silently wrapping. The reference interpreter limits each loop to 100,000 iterations and function-call nesting to 200 levels to bound runaway execution.

The prototype has a conservative static checker with optional explicit annotations for variables and function signatures. It checks annotated function arguments, return expressions, and complete return paths, plus inferred primitive operations. Unannotated function parameters remain Unknown; function return types are inferred when the checker can prove them. The experimental C11 backend compiles a limited typed subset to native executables through GCC or Clang. It supports Int, Float, Bool, and selected immutable Text operations, including Unicode-aware indexing and iteration, Text search, length, emptiness checks, repetition, and concatenation, alongside numeric helpers. It does not yet support native lists, modules, dynamic Text conversions, or the complete reference language.

The reference interpreter supports top-level relative import statements. Imported files may import other files; modules are loaded once, including shared dependencies, and import cycles are rejected. All modules currently share one namespace; top-level statements execute once. The native backend does not yet support modules.

## Planned features
Complete static typing and inference, richer collections, modules, structured runtime errors, a complete native compiler, advanced optimization, debugging support, and a finished standard library are not yet implemented. The current static checker, immutable IR, optimizer, and limited C11 backend are early foundations, not finished versions of those systems.

## Type and memory design
See TYPE_SYSTEM.md and MEMORY_MODEL.md. These are design proposals, not implemented guarantees.

## Compiler direction
See ARCHITECTURE.md for the proposed compiler pipeline.

## Compatibility
FROST is experimental. Syntax and semantics may change before a stable 1.0 release.
