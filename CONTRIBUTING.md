# Contributing to FROST

Thanks for your interest in FROST!

FROST is experimental, so the most useful early contributions are:
- Clear bug reports with a minimal example.
- Suggestions about syntax and language behavior.
- Tests that describe expected behavior.
- Documentation improvements.

## Before proposing a large change

Open an issue describing the problem and proposed solution first. This helps keep the language coherent while its foundations are still being designed.

## Development status

The prototype is not production-ready. Avoid using it for important software or relying on its behavior as a stable specification.

## Code of conduct

Be respectful, constructive, and welcoming. Critique ideas and code, not people.

## Running the project

- Install Python 3.10 or newer.
- Run the tests with `python -m unittest discover -s tests -v` (or `make test` when Make is available).
- Run the reference example with `python prototype/frost.py examples/hello.frost`.
- For the experimental native backend, install GCC or Clang and run `python -m prototype.compiler examples/native_numeric.frost -o native-program`.
- Run the local interpreter/native benchmark with `python -m benchmarks.bench --repeats 5`.

The experimental native backend supports the documented typed numeric/Boolean features plus a limited immutable Text subset. Check `README.md` and `ARCHITECTURE.md` for the exact supported features and current limitations. Add a regression test whenever a language behavior changes.
