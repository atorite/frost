"""Benchmark FROST's parse, IR lowering, and IR optimization stages.

Run with: python -m benchmarks.ir --lines 1000 --repeats 9
Each stage is timed independently on the same generated program.
"""
from __future__ import annotations

import argparse
import statistics
import time

from prototype.frost import Parser, lex
from prototype.ir import lower
from prototype.ir_optimizer import optimize
from prototype.typecheck import check


def make_source(lines: int) -> str:
    return "\n".join(
        f"let value_{index} = ({index} + 7) * 3 - 2"
        for index in range(lines)
    )


def median_ms(samples: list[float]) -> float:
    return statistics.median(samples)


def measure(source: str, repeats: int) -> tuple[float, float, float, float, float, int]:
    lex_samples: list[float] = []
    parse_samples: list[float] = []
    check_samples: list[float] = []
    lower_samples: list[float] = []
    optimize_samples: list[float] = []
    token_count = 0

    for _ in range(repeats):
        start = time.perf_counter_ns()
        tokens = lex(source)
        lex_samples.append((time.perf_counter_ns() - start) / 1_000_000)

        start = time.perf_counter_ns()
        statements = Parser(tokens).parse()
        parse_samples.append((time.perf_counter_ns() - start) / 1_000_000)
        token_count = len(tokens)

        start = time.perf_counter_ns()
        check(statements)
        check_samples.append((time.perf_counter_ns() - start) / 1_000_000)

        start = time.perf_counter_ns()
        program = lower(statements)
        lower_samples.append((time.perf_counter_ns() - start) / 1_000_000)

        start = time.perf_counter_ns()
        optimize(program)
        optimize_samples.append((time.perf_counter_ns() - start) / 1_000_000)

    return (
        median_ms(lex_samples),
        median_ms(parse_samples),
        median_ms(check_samples),
        median_ms(lower_samples),
        median_ms(optimize_samples),
        token_count,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark FROST lexing, parsing, IR lowering, and optimization."
    )
    parser.add_argument("--lines", type=int, default=1000)
    parser.add_argument("--repeats", type=int, default=9)
    args = parser.parse_args()
    if args.lines < 1 or args.repeats < 1:
        parser.error("--lines and --repeats must be positive")

    source = make_source(args.lines)
    lex_ms, parse_ms, check_ms, lower_ms, optimize_ms, tokens = measure(source, args.repeats)
    total_ms = lex_ms + parse_ms + check_ms + lower_ms + optimize_ms

    print(f"Source lines:       {args.lines:,}")
    print(f"Source bytes:       {len(source.encode('utf-8')):,}")
    print(f"Tokens:             {tokens:,}")
    print(f"Median lex time:    {lex_ms:.3f} ms")
    print(f"Median parse time:  {parse_ms:.3f} ms")
    print(f"Static check time:  {check_ms:.3f} ms")
    print(f"IR lowering time:   {lower_ms:.3f} ms")
    print(f"IR optimize:        {optimize_ms:.3f} ms")
    print(f"Measured pipeline:  {total_ms:.3f} ms")
    print(f"Pipeline rate:      {args.lines / (total_ms / 1000):,.0f} lines/second")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
