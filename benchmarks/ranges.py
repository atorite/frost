"""Measure interpreter and native performance on range-loop workloads.

Run with: python -m benchmarks.ranges --sizes 1000 10000 100000 --repeats 5

These are end-to-end local measurements: interpreter timings include parsing
and static checking, while native timings include process startup.
"""
from __future__ import annotations

import argparse
import platform
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

from prototype.compiler import compile_file
from prototype.frost import run


def source_for(limit: int, step: int) -> str:
    return (
        "let total: Int = 0\n"
        f"for value in range(0, {limit}, {step}) {{\n"
        "    set total = total + value\n"
        "}\n"
        "print(total)\n"
    )


def median_ms(samples: list[float]) -> float:
    return statistics.median(samples) * 1000


def measure(sizes: list[int], repeats: int) -> None:
    compiler = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if compiler is None:
        raise SystemExit("Install GCC or Clang and ensure it is on PATH.")

    print(f"Platform: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"C compiler: {compiler}")
    print("Native flags: -O3 -march=native")
    print(f"Repeats: {repeats}")
    print("Workload | Limit | Interpreter ms | Native ms | Compile ms")

    with tempfile.TemporaryDirectory(prefix="frost-range-benchmark-") as temporary:
        root = Path(temporary)
        for limit in sizes:
            for step, label in ((1, "ascending"), (3, "stride-3")):
                source_text = source_for(limit, step)
                source = root / f"{label}-{limit}.frost"
                executable = root / f"{label}-{limit}"
                source.write_text(source_text, encoding="utf-8")
                expected = run(source_text)

                compile_started = time.perf_counter()
                compile_file(source, executable, compiler=compiler, native_cpu=True)
                compile_ms = (time.perf_counter() - compile_started) * 1000

                # Warm up the executable before collecting timed samples.
                warmup = subprocess.run(
                    [str(executable)], capture_output=True, text=True, check=True
                )
                if warmup.stdout.splitlines() != expected:
                    raise RuntimeError(f"Native output mismatch for {label} limit {limit}")

                interpreter_samples: list[float] = []
                native_samples: list[float] = []
                for _ in range(repeats):
                    started = time.perf_counter()
                    interpreted = run(source_text)
                    interpreter_samples.append(time.perf_counter() - started)
                    if interpreted != expected:
                        raise RuntimeError("Interpreter produced inconsistent output")

                    started = time.perf_counter()
                    native = subprocess.run(
                        [str(executable)], capture_output=True, text=True, check=True
                    )
                    native_samples.append(time.perf_counter() - started)
                    if native.stdout.splitlines() != expected:
                        raise RuntimeError(
                            f"Native output mismatch for {label} limit {limit}"
                        )

                print(
                    f"{label:10} | {limit:5d} | "
                    f"{median_ms(interpreter_samples):14.3f} | "
                    f"{median_ms(native_samples):9.3f} | {compile_ms:10.2f}"
                )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare FROST interpreter and native range-loop workloads."
    )
    parser.add_argument("--sizes", type=int, nargs="+", default=[1000, 10000, 100000])
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if any(size < 1 or size > 100000 for size in args.sizes):
        parser.error("each size must be between 1 and 100000")
    if args.repeats < 1 or args.repeats > 100:
        parser.error("--repeats must be between 1 and 100")
    measure(args.sizes, args.repeats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
