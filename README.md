# FROST

**FROST** is an experimental, open-source programming language project focused on a long-term goal: combining high performance with strong memory safety in a language that can serve many kinds of software.

> Status: very early development. FROST is not yet production-ready, and no performance claims have been established.

## Project goals

- **Performance:** build toward efficient native compilation and measurable performance.
- **Memory safety:** make unsafe memory behavior difficult or impossible in ordinary code.
- **General purpose:** aim to support applications, tools, systems software, and more.
- **Cross-platform:** design the language and toolchain with multiple operating systems and architectures in mind.
- **Open development:** publish the design, implementation, tests, and discussions.

## Current status

The project has a Python reference interpreter, an early static checker, and an experimental C11 backend for a limited typed numeric/Boolean subset and basic immutable Text operations. The backend can emit portable C source or invoke GCC/Clang to build an executable; it is not yet a complete optimizing compiler.

Start with the [Language Guide](LANGUAGE_GUIDE.md). See [SPEC.md](SPEC.md), [TYPE_SYSTEM.md](TYPE_SYSTEM.md), [MEMORY_MODEL.md](MEMORY_MODEL.md), and [ARCHITECTURE.md](ARCHITECTURE.md) for the evolving design. See [ROADMAP.md](ROADMAP.md) for planned milestones.

## Install the development CLI

From the repository root:

```bash
python -m pip install -e .
frost --version
frost --check examples/hello.frost
frost examples/hello.frost
frostc examples/native_numeric.frost -o native-program
```

The editable install exposes `frost` and `frostc`. Native compilation still requires GCC or Clang.

## Learn FROST quickly

FROST has its own design: braces define code blocks, types remain available, and the language keeps its own compiler and runtime. The goal is to remove unnecessary ceremony, not to copy another language. Start with simple assignments, clear function definitions, and readable conditional branches:

```frost
name = "FROST"
score = 10

def greet(person) {
    return "Hello, " + person
}
 
if score >= 10 {
    print(greet(name))
} elif score > 0 {
    print("Getting started")
} else {
    print("Try again")
}
```

You can still use explicit `let`, `set`, `fn`, type annotations, and the complete existing language. Static type errors now include the source filename, line, column, and a caret pointing to the expression that needs attention. The beginner syntax is an easier entry point, not a separate or reduced language.

Run [examples/easy_start.frost](examples/easy_start.frost) with the reference interpreter.

## Examples

The repository includes runnable examples for the reference interpreter:

```bash
python prototype/frost.py examples/hello.frost
python prototype/frost.py examples/text_processing.frost
python prototype/frost.py examples/collections.frost
python prototype/frost.py examples/collection_tools.frost
python prototype/frost.py examples/conversions.frost
python prototype/frost.py examples/copying_lists.frost
python -m prototype.compiler examples/native_text.frost -o native-text
./native-text
```

`text_processing.frost` demonstrates the full reference-interpreter text toolkit. `native_text.frost` is a runnable example of the smaller native Text subset, including Unicode iteration, indexing, searching, concatenation, emptiness checks, and repetition. `collections.frost`, `collection_tools.frost`, `conversions.frost`, and `copying_lists.frost` demonstrate reference-interpreter collection and conversion features; lists and general collection iteration are not yet available in the native backend.

## Parser safety

Parser and syntax errors include the source filename, line, column, and a caret at the point where parsing failed. The same diagnostic format is used for imported modules, so errors in a dependency point to that module rather than only the entry file.

The parser limits nested expressions, blocks, and generic type annotations to 128 levels. Programs that exceed this limit receive a normal FROST diagnostic instead of exhausting the host interpreter's call stack. This is a defensive implementation limit, not a limit on the number of statements or total program size.

## Try the prototype

The prototype requires Python 3.10 or newer (CI-tested on Python 3.10–3.13). The reference interpreter supports variables, reassignment, arithmetic, Boolean logic, comparisons, conditional branches, bounded loops, typed lists and indexing, named functions, return values, a static checker, and checked signed 64-bit integer arithmetic. `print(value1, value2, ...)` writes multiple values on one space-separated line in both the interpreter and supported native numeric programs. The `assert` builtin checks Boolean assumptions and evaluates an optional Text explanation only when a check fails. Numeric `sum` checks its final integer result against FROST's signed 64-bit range; `average` rejects empty lists, and both reject Boolean or non-numeric elements. The standard-library prototype also includes text conversion/search/split/join/count/replacement, list insertion/removal/reversal, numeric aggregation, and numeric helpers including `sqrt(value)`, `floor(value)`, `ceil(value)`, and `round(value)` and `sign(value)`; square root returns a Float, while floor, ceil, round, and sign return Int values. Rounding uses half-away-from-zero semantics; sign returns -1, 0, or 1 and rejects NaN. It is a development interpreter for experimenting with semantics, not a production runtime or native compiler.

```bash
python prototype/frost.py examples/hello.frost
```

## Experimental native compiler

Install GCC or Clang, then compile a supported numeric FROST program:

```bash
python -m prototype.compiler examples/native_numeric.frost -o native-program
# Optional: tune the binary for this exact CPU (less portable)
python -m prototype.compiler examples/native_numeric.frost --native-cpu -o native-program
./native-program
```

Check syntax and static types without building or installing a C compiler:
```bash
python -m prototype.compiler examples/native_numeric.frost --check
```

This checks the language front end and lowers the program to FROST IR; it does not guarantee that every feature is supported by the experimental native backend.

Check whether the experimental native backend supports a program without invoking GCC or Clang:
```bash
python -m prototype.compiler examples/native_numeric.frost --check-native
```

`--check-native` runs the front end and native C code generator. It catches unsupported native features such as lists and dynamic Text conversions, but does not compile or execute generated C; a successful check is not a substitute for a native build.

You can also inspect or compile the generated C yourself. This mode only needs Python and writes C source without invoking a C compiler:

```bash
python -m prototype.compiler examples/native_numeric.frost --emit-c -o native-program.c
```

The first backend requires explicit types on every function parameter and return. It supports Int, Float, Bool, and basic immutable Text values: string literals, Text variables, typed Text function parameters and returns, printing, value-based comparisons, concatenation, Unicode-aware indexing and iteration, Unicode code-point length, substring search, prefix/suffix checks, Unicode-aware index_of, non-overlapping substring count, is_empty, and bounded repeat_value. Managed temporary Text allocations are released when the native program exits. Native `to_text` supports Int, Bool, and Text values; Float conversion is intentionally rejected until its formatting can exactly match the reference interpreter. Lists and general collection iteration remain unsupported. Numeric `to_int`/`to_float` conversions, `assert` (with an optional literal Text message), and the `abs`, `min`, `max`, `clamp`, `lerp`, `sqrt`, `floor`, `ceil`, `round`, and `sign` built-ins are also supported. Native `to_int` truncates toward zero and rejects non-finite or out-of-range Float values. See [ARCHITECTURE.md](ARCHITECTURE.md) for the exact boundary. Generated integer addition, subtraction, multiplication, negation, and absolute-value operations use checked signed 64-bit arithmetic implemented with standard C11 limits rather than compiler-specific overflow built-ins. The generated program also checks at compile time that the C implementation provides the exact 64-bit `long long` range required by FROST. Overflow is reported as a FROST runtime error instead of invoking signed-integer undefined behavior. Generated native code is compiled in strict C11 mode, with compiler extensions rejected; the optional native-CPU tuning flag remains opt-in for portability.

## Compiler internals

The immutable intermediate representation can be inspected with read-only structural analysis:

```python
from prototype.ir import parse_to_ir
from prototype.ir_analysis import analyze, call_graph

program = parse_to_ir("fn answer() -> Int { return 42 }")
print(analyze(program))
print(call_graph(program).as_dict())
```

IR metrics report expression/statement counts, function count, expression depth, and operation frequencies. The direct call graph records statically visible named calls per function; it is analysis metadata, not a proof of reachability or runtime behavior.

## IR inspection

Inspect the lowered IR without invoking a native compiler:

```bash
frostc examples/native_numeric.frost --dump-ir
frostc examples/native_numeric.frost --dump-ir-stats
frostc examples/native_numeric.frost --dump-call-graph
```

The `--dump-ir` command prints a deterministic, readable view of the lowered program. The metrics and call-graph commands report structural counts and direct named calls discovered in functions. The call-graph report also identifies mutually recursive function groups, including self-recursion; its iterative graph traversal handles large call graphs without relying on Python's recursion limit. These are static inspection tools, not runtime profilers.

## Contributing

FROST is being developed in the open. Early feedback on the language design, examples, tests, and documentation is welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

The project is intended to be free and open source. The exact license has not yet been selected; do not assume that the code is licensed for reuse until a license file is added.

## Benchmarks

Run the local interpreter/native comparison with:

```bash
python -m benchmarks.bench --repeats 5
```

The harness verifies matching output before reporting timings. Results are machine-specific and are not proof of superiority over other languages. See [benchmarks/README.md](benchmarks/README.md).


## Create a project

After installing FROST, create a starter project:

```sh
frost new hello
cd hello
frost main.frost
```

The generator creates a runnable beginner-friendly `main.frost` (using simple assignments and `def`) and a project README. This is a starter scaffold, not a web or game framework; those APIs are planned ecosystem work.
