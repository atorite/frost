# FROST Language Guide (Prototype)

This guide describes the behavior currently implemented by the reference interpreter. FROST is experimental; syntax and semantics can still change.

## Running a program

Save source as a `.frost` file and run it with Python 3.10 or newer:

    python prototype/frost.py examples/hello.frost

The experimental native compiler supports a smaller subset:

    python -m prototype.compiler examples/native_numeric.frost -o native-program
    ./native-program

## Start with the simplest syntax

You do not need to write `let` or `set` for ordinary variables. The first assignment creates a variable; later assignments update it. Add a type only when it helps:

    name = "FROST"
    score = 10
    score = score + 1
    level: Int = 2

You can write functions with either `def` or `fn`, and conditional branches with either `elif` or `else if`. Both spellings use the same FROST functions, types, compiler and runtime.

    def greet(person) {
        return "Hello, " + person
    }

    if score > 10 {
        print("high")
    } elif score == 10 {
        print("exactly ten")
    } else {
        print("low")
    }

The checker points to the source line and column, suggests a likely spelling when an unknown name closely matches another name, prints the relevant line, and marks the error location with a caret. This makes beginner mistakes easier to find without hiding the underlying type rules. The project generator also starts with this beginner-friendly style. FROST keeps its brace-based blocks and type system; these conveniences are part of FROST, not a compatibility mode. The original explicit forms remain supported: `let`, `set`, `fn`, and `else if`. Type annotations, braces, and all existing language features remain available.

See [examples/easy_start.frost](examples/easy_start.frost) for a complete beginner example.

## Modules and imports

The reference interpreter supports relative file imports. Import a sibling module by its filename, with the optional .frost extension omitted:

    import "math"
    print(double(21))

Imports are allowed only at the top level of a file and resolve relative to the importing file. Imported files may import other files, and each file is loaded once per program, including diamond-shaped dependency graphs. Cycles and missing files produce clear errors; lexer and syntax errors identify the file being parsed, and type errors inside imported functions point back to their original source lines. Modules currently share one namespace, and top-level statements in imported files execute once. The experimental native compiler does not yet support modules.

## Statements and comments

Statements are separated by a newline or semicolon. A hash starts a comment:

    # A comment
    let answer = 40
    set answer = answer + 2
    print(answer)

## Values and types

The prototype supports:
- `Int`: checked signed 64-bit integer.
- `Float`: decimal number.
- `Bool`: `true` or `false`.
- `Text`: double-quoted text.
- `Unit`: the value returned by a function with no return expression.
- `List<T>`: homogeneous lists.

Variables may use inferred types or annotations:

    let score = 42
    let title: Text = "FROST"
    let values: List<Int> = [2, 4, 6]

Use `set` to reassign an existing variable:

    set score = score + 1

Integer overflow is reported rather than silently wrapping. A value outside the signed 64-bit range is rejected.

## Operators

- Arithmetic: `+`, `-`, `*`, `/`
- Comparisons: `==`, `!=`, `<`, `<=`, `>`, `>=`
- Boolean: `and`, `or`, `not`

`+` supports numbers or two text values. Boolean operators short-circuit. Conditions must be Boolean; values are never treated as truthy or falsey.

## Collection helpers

    let values: List<Int> = [4, 2, 4, 1, 2]
    print(sorted(values))  # [1, 2, 2, 4, 4]
    print(unique(values))  # [4, 2, 1]
    print(first(values))   # 4
    print(last(values))    # 2
    print(take(values, 3))
    print(drop(values, 2))

`index_of(target, value)` returns the first zero-based match or -1; it supports text and lists. `any(list)` and `all(list)` evaluate Boolean lists (including empty lists). `extend(target, source)` appends another compatible list to the target. `sorted` accepts homogeneous numeric or text lists and returns a new sorted list. `unique` preserves the order of first occurrences. `first` and `last` reject empty values. `take` and `drop` accept text or lists and a non-negative Int count; counts larger than the value length are allowed.

These collection helpers currently run in the reference interpreter. The native backend supports a smaller Text subset, documented below, but does not yet support native lists.

## Functions

Function parameters and return types may be annotated:

    fn double(value: Int) -> Int {
        return value * 2
    }

    print(double(21))

The checker validates annotated arguments and return values and checks that typed non-Unit functions return on every path. Unannotated parameters remain Unknown. The checker infers return types when it can prove a consistent result; functions with no return value have Unit return type.

## Conditions

    if score >= 90 {
        print("excellent")
    } else if score >= 60 {
        print("passed")
    } else {
        print("try again")
    }

Blocks have local scope. Use assignments to update an outer variable.

## Loops

A `while` loop repeats while its Boolean condition is true:

    let count = 0
    while count < 3 {
        print(count)
        set count = count + 1
    }

A `for-in` loop iterates over a list, text, or range:

    for value in [3, 5, 8] {
        print(value)
    }

    for index in range(1, 5) {
        print(index)
    }

`range` accepts one, two, or three Int arguments. A zero step is invalid. `break` exits the nearest loop and `continue` skips to its next iteration. The reference interpreter limits each while loop and each range/for loop to 100,000 iterations/items.

## Printing several values

Use `print()` for a blank line, or pass multiple expressions to one `print` call. FROST evaluates arguments from left to right and separates their displayed values with a space. A trailing comma is allowed:

    name = "FROST"
    score = 42
    print("Name:", name, "Score:", score)

This produces `Name: FROST Score: 42` on one line.

## Assertions

Use an assertion to make an assumption explicit:

    score = 42
    assert(score > 0)
    assert(score < 100, "score is outside the expected range")

The condition must be Bool. The optional message must be Text and is evaluated only when the condition is false. A failed assertion stops the current program with a clear assertion error.

## Lists and built-ins

Scientific notation is supported for Float literals, including `1e3`, `1.25e-2`, and `6E+2`. Float literals must evaluate to finite values; literals that overflow to infinity are rejected.\n\nThe reference interpreter provides explicit conversions: `to_int(value)` converts an Int, Float, or base-10 Text value to a signed 64-bit Int (Float values are truncated toward zero); `to_float(value)` converts an Int, Float, or numeric Text value to a finite Float; and `to_text(value)` formats any FROST value as Text. Invalid numeric text, booleans, and out-of-range values are rejected by numeric conversions. These three conversion built-ins are currently interpreter features and are not yet supported by the experimental native backend.

List literals use square brackets and zero-based indexing:

    let numbers: List<Int> = [10, 20, 30]
    print(numbers[1])
    push(numbers, 40)
    print(len(numbers))

`copy(value)` returns an independent shallow copy of a list, or the same immutable Text value. Mutating the copied list does not change the original list. `concat(a, b)` joins two Text values or creates a new combined copy of two compatible lists. `repeat_value(value, count)` repeats Text or a list into a new value; count must be a non-negative Int and the result is size-limited. `len` accepts text or a list. `is_empty(value)` returns whether text or a list has no items. `clear(list)` empties a list in place and returns Unit; the list remains available for later insertions. `reverse(value)` returns a reversed copy of Text or a list. `sorted(list)` returns a sorted copy of a homogeneous numeric or text list. `unique(list)` removes duplicates while preserving first-occurrence order. `first(value)` and `last(value)` return an endpoint from non-empty text or a list. `take(value, count)` keeps the first `count` items; `drop(value, count)` removes them. `slice(value, start, end)` returns a copy of the half-open range from `start` up to (but not including) `end` for text or lists; indexes must be non-negative Int values and `end` cannot be less than `start`. An end beyond the value length is safely clamped by slicing semantics. Negative counts are errors. `count(target, value)` counts non-overlapping text matches or matching list elements; searching for empty text is rejected. `contains(target, value)` searches for a substring in Text or an element in a list, returning a Bool. `starts_with(text, prefix)` and `ends_with(text, suffix)` return Bool values. `replace(text, old, new)` returns a new Text value with matching occurrences replaced. `split(text, separator)` returns a `List[Text]` and rejects an empty separator. `upper(text)`, `lower(text)`, and `trim(text)` provide Unicode-aware case conversion and surrounding-whitespace removal. `join(parts, separator)` combines a `List[Text]` into one Text value. `reverse(value)` returns a reversed copy of Text or a list. `count(target, value)` counts non-overlapping text matches or matching list elements; searching for empty text is rejected. `sum(numbers)` totals a numeric list and checks signed 64-bit overflow for an integer result (an empty list totals zero); `average(numbers)` returns its arithmetic mean and rejects an empty list. `push` appends one value to a list. `insert(list, index, value)` inserts at a zero-based position (including the end). `pop(list)` removes and returns the last element; `remove_at(list, index)` removes and returns an element at a zero-based position. Invalid indexes and empty pops are errors. The numeric helpers `abs(value)`, `min(a, b, ...)`, `max(a, b, ...)`, and `clamp(value, lower, upper)`, plus `lerp(start, end, amount)`, accept numeric values; `min` and `max` require at least two arguments. `clamp` requires exactly three arguments and rejects a lower bound greater than its upper bound. `lerp` returns the linear interpolation between its first two values at the supplied amount; amounts outside 0–1 extrapolate. `abs` preserves Int/Float type and reports overflow for the minimum signed 64-bit integer. `min` and `max` return the numeric minimum or maximum, with mixed Int/Float inputs producing a Float-compatible result. Negative indices are not supported in the current prototype.

## Native compiler boundary

The C11 backend requires explicitly typed function parameters and return types. It supports Int, Float, Bool, and a basic immutable Text subset: Text literals and variables, typed Text parameters and returns, printing, value-based comparisons, concatenation, Unicode-aware indexing and iteration, `len(Text)`, `contains`, `starts_with`, `ends_with`, `index_of`, `count`, `is_empty`, and bounded `repeat_value(Text, Int)`. Text temporary allocations are tracked and released when the native program exits; Text iteration gives each code point a distinct allocation so saved values remain stable. Numeric conversions, assertions with literal Text messages, and the documented numeric helpers are also supported. Native lists, dynamic Text conversions, modules, and some reference-interpreter built-ins remain unsupported. Use `examples/native_text.frost` as a runnable example. A native build requires GCC or Clang.

The interpreter is the broader semantic prototype; native compilation support is still experimental.
