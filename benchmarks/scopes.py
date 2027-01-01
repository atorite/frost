"""Measure lexical-scope lookup costs at increasing nesting depths.

Run with: python -m benchmarks.scopes --repeats 9 --lookups 10000
This isolates environment operations; it is not a whole-program benchmark.
"""
from __future__ import annotations

import argparse
import statistics
import time

from prototype.frost import Environment


def make_chain(depth: int) -> Environment:
    root = Environment({"answer": 42})
    current = root
    for _ in range(depth - 1):
        current = Environment({}, current)
    return current


def median_ns(operation, repeats: int) -> float:
    samples = []
    for _ in range(repeats):
        started = time.perf_counter_ns()
        operation()
        samples.append((time.perf_counter_ns() - started) / repeats_lookup_count)
    return statistics.median(samples)


repeats_lookup_count = 1


def measure(repeats: int, lookups: int) -> None:
    global repeats_lookup_count
    repeats_lookup_count = lookups
    print("Depth | get ns/op | contains ns/op | assign ns/op")
    print("------|-----------|---------------|-------------")
    for depth in (1, 2, 4, 8, 16, 32, 64, 128, 256):
        environment = make_chain(depth)
        root = environment
        while root.parent is not None:
            root = root.parent

        def get_many():
            for _ in range(lookups):
                if environment.get("answer") != 42:
                    raise RuntimeError("lookup returned an incorrect value")

        def contains_many():
            for _ in range(lookups):
                if not environment.contains("answer"):
                    raise RuntimeError("contains returned an incorrect value")

        def assign_many():
            for value in range(lookups):
                environment.assign("answer", value)

        get_ns = median_ns(get_many, repeats)
        contains_ns = median_ns(contains_many, repeats)
        assign_ns = median_ns(assign_many, repeats)
        print(f"{depth:5d} | {get_ns:9.1f} | {contains_ns:13.1f} | {assign_ns:11.1f}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark FROST lexical environment operations.")
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--lookups", type=int, default=10000)
    args = parser.parse_args()
    if args.repeats < 1 or args.lookups < 1:
        parser.error("--repeats and --lookups must be positive")
    measure(args.repeats, args.lookups)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
