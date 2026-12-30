"""Measure FROST lexer and parser throughput on generated source files.

This is a front-end microbenchmark only: it does not measure native execution.
Run with: python -m benchmarks.frontend --lines 1000 --repeats 9
"""
from __future__ import annotations

import argparse
import statistics
import time

from prototype.frost import Parser, lex


def make_source(lines: int) -> str:
    return "\n".join(f"let value_{index} = {index} + 1" for index in range(lines))


def measure(source: str, repeats: int) -> tuple[float, float, int]:
    lex_times = []
    parse_times = []
    token_count = 0

    for _ in range(repeats):
        start = time.perf_counter_ns()
        tokens = lex(source)
        lex_times.append((time.perf_counter_ns() - start) / 1_000_000)

        start = time.perf_counter_ns()
        Parser(tokens).parse()
        parse_times.append((time.perf_counter_ns() - start) / 1_000_000)
        token_count = len(tokens)

    return statistics.median(lex_times), statistics.median(parse_times), token_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark FROST lexer and parser throughput.")
    parser.add_argument("--lines", type=int, default=1000, help="Number of generated source lines")
    parser.add_argument("--repeats", type=int, default=9, help="Measurement repetitions")
    args = parser.parse_args()
    if args.lines < 1 or args.repeats < 1:
        parser.error("--lines and --repeats must be positive")

    source = make_source(args.lines)
    lex_ms, parse_ms, tokens = measure(source, args.repeats)
    total_ms = lex_ms + parse_ms

    print(f"Source lines:       {args.lines:,}")
    print(f"Source bytes:       {len(source.encode('utf-8')):,}")
    print(f"Tokens:             {tokens:,}")
    print(f"Median lex time:    {lex_ms:.3f} ms")
    print(f"Median parse time:  {parse_ms:.3f} ms")
    print(f"Lex + parse:        {total_ms:.3f} ms")
    print(f"Front-end rate:     {args.lines / (total_ms / 1000):,.0f} lines/second")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
