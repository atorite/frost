"""Measure native code generation, C compilation, and execution separately.

Run with: python -m benchmarks.native --repeats 5
The benchmark verifies native output against the reference interpreter.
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

from prototype.c_backend import generate_c
from prototype.frost import run


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "benchmarks" / "numeric_loop.frost"


def median_ms(samples: list[float]) -> float:
    return statistics.median(samples) * 1000


def measure(repeats: int) -> int:
    source = SOURCE.read_text(encoding="utf-8")
    expected = run(source)
    compiler = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if compiler is None:
        raise SystemExit("Install GCC or Clang and ensure it is on PATH.")

    generation_samples: list[float] = []
    compilation_samples: list[float] = []
    execution_samples: list[float] = []

    with tempfile.TemporaryDirectory(prefix="frost-native-benchmark-") as temporary:
        root = Path(temporary)
        generated_path = root / "program.c"

        for index in range(repeats):
            started = time.perf_counter()
            generated = generate_c(source)
            generation_samples.append(time.perf_counter() - started)

            generated_path.write_text(generated, encoding="utf-8")
            executable = root / f"program-{index}"
            started = time.perf_counter()
            result = subprocess.run(
                [
                    compiler,
                    "-std=c11",
                    "-O3",
                    "-march=native",
                    "-Wall",
                    "-Wextra",
                    str(generated_path),
                    "-o",
                    str(executable),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            compilation_samples.append(time.perf_counter() - started)
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or "C compiler failed")

            # One untimed warm-up reduces first-run noise.
            warmup = subprocess.run(
                [str(executable)], capture_output=True, text=True, check=True
            )
            if warmup.stdout.splitlines() != expected:
                raise RuntimeError("Native output differs from the reference interpreter")

            started = time.perf_counter()
            native = subprocess.run(
                [str(executable)], capture_output=True, text=True, check=True
            )
            execution_samples.append(time.perf_counter() - started)
            if native.stdout.splitlines() != expected:
                raise RuntimeError("Native output differs from the reference interpreter")

    print(f"Platform:             {platform.platform()}")
    print(f"Python:               {platform.python_version()}")
    print(f"C compiler:           {compiler}")
    print("Optimization level:    -O3")
    print("CPU tuning:            -march=native")
    print(f"Source bytes:         {len(source.encode('utf-8')):,}")
    print(f"Repetitions:          {repeats}")
    print(f"Median IR/C generation: {median_ms(generation_samples):.3f} ms")
    print(f"Median C compilation: {median_ms(compilation_samples):.3f} ms")
    print(f"Median native runtime: {median_ms(execution_samples):.3f} ms")
    print(f"Verified output:      {expected[0]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Measure FROST native generation, compilation, and execution separately."
    )
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 50:
        parser.error("--repeats must be between 1 and 50")
    return measure(args.repeats)


if __name__ == "__main__":
    raise SystemExit(main())
