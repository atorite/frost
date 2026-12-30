# FROST Benchmarks

Run from the repository root:

    python -m benchmarks.bench --repeats 5

The harness compiles benchmarks/numeric_loop.frost, runs the same program through the reference interpreter and the native backend, verifies identical output, and reports local median execution times plus compilation time.

Benchmark results depend on the machine, operating system, Python version, C compiler, and compiler flags. Do not compare results unless those conditions and the exact source revision are recorded. This harness is an initial measurement tool, not evidence that FROST is faster than another language.
