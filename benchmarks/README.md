# FROST Benchmarks

## Lexer and parser throughput

Run from the repository root:

    python -m benchmarks.frontend --lines 1000 --repeats 9

This generates a deterministic source file in memory and reports median lexing time, parsing time, combined front-end time, token count, and source lines per second. Increase `--lines` to test larger inputs, such as 10,000 or 100,000 lines.

This measures FROST's current Python prototype front end. It is not a native compiler benchmark and must not be presented as a comparison with another language or tool unless the same input, machine, and measurement method are used.

## Intermediate representation pipeline\n\nRun:\n\n    python -m benchmarks.ir --lines 1000 --repeats 9\n\nThis reports median lexing, parsing, static-checking plus IR-lowering, and IR-optimization times separately. It uses generated arithmetic declarations and reports the combined measured pipeline rate. The type-checking and lowering stage is intentionally grouped because the current public IR entry point validates programs before lowering. This is a Python prototype microbenchmark, not a native compilation or runtime benchmark.\n\n## Interpreter versus native execution

Run:

    python -m benchmarks.bench --repeats 5

The harness compiles benchmarks/numeric_loop.frost, runs the same program through the reference interpreter and the native backend, verifies identical output, and reports local median execution times plus compilation time.

Benchmark results depend on the machine, operating system, Python version, C compiler, and compiler flags. Record those conditions and the exact source revision. These harnesses are measurement tools, not evidence that FROST is faster than another language.
