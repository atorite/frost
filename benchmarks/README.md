# FROST Benchmarks

## Lexer and parser throughput

Run from the repository root:

    python -m benchmarks.frontend --lines 1000 --repeats 9

This generates a deterministic source file in memory and reports median lexing time, parsing time, combined front-end time, token count, and source lines per second. Increase `--lines` to test larger inputs, such as 10,000 or 100,000 lines.

This measures FROST's current Python prototype front end. It is not a native compiler benchmark and must not be presented as a comparison with another language or tool unless the same input, machine, and measurement method are used.

## Lexical scope lookup

Run:

    python -m benchmarks.scopes --repeats 9 --lookups 10000

This isolates variable lookup, existence checks, and assignment through lexical
environment chains at increasing nesting depths. It reports median nanoseconds
per operation and checks lookup results. It is a microbenchmark, not a whole
program performance comparison.

## Intermediate representation pipeline

Run:

    python -m benchmarks.ir --lines 1000 --repeats 9

This reports median lexing, parsing, static checking, IR lowering, and IR optimization times separately. It uses generated arithmetic declarations and reports the combined measured pipeline rate. This is a Python prototype microbenchmark, not a native compilation or runtime benchmark.

## Native compiler pipeline

Run:

    python -m benchmarks.native --repeats 5

This reports native IR/C generation, external C compiler time, and native executable runtime separately. The native benchmark uses `-O3 -march=native` to measure a machine-tuned executable. Such binaries may not run on older or different CPUs. For portable release builds, omit `--native-cpu` (the compiler still defaults to `-O3`). It checks the native program's output against the reference interpreter on every repetition. It also prints platform, Python version, C compiler, source size, and repetition count.

## Interpreter versus native execution

Run:

    python -m benchmarks.bench --repeats 5

The harness compiles `benchmarks/numeric_loop.frost`, runs the same program through the reference interpreter and the native backend, verifies identical output, and reports local median execution times plus compilation time.

Benchmark results depend on the machine, operating system, Python version, C compiler, and compiler flags. Record those conditions and the exact source revision. These harnesses are measurement tools, not evidence that FROST is faster than another language.


## Range-loop scaling

Run:

    python -m benchmarks.ranges --sizes 1000 10000 100000 --repeats 5

This runs ascending and strided integer-range workloads at each requested size.
For every case it verifies that the interpreter and native executable produce
identical output, then reports their median end-to-end run times and the native
compile time. The interpreter measurement includes parsing and static checking;
the native measurement includes starting the compiled process. Treat the
figures as local workload measurements, not isolated instruction throughput.
The harness uses the same source for both execution paths and prints the
platform and compiler details needed to record a result.
