"""Compare reference interpreter and experimental native backend.

Results are local measurements, not universal performance claims.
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


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "benchmarks" / "numeric_loop.frost"


def measure(repeats: int = 3) -> None:
    source = SOURCE.read_text(encoding="utf-8")
    expected = run(source)
    compiler = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not compiler:
        raise SystemExit("Install GCC or Clang to run the native benchmark.")

    with tempfile.TemporaryDirectory(prefix="frost-benchmark-") as temporary:
        executable = Path(temporary) / "numeric-loop"
        compile_started = time.perf_counter()
        compile_file(SOURCE, executable, compiler=compiler, native_cpu=True)
        compile_seconds = time.perf_counter() - compile_started

        interpreter_times = []
        native_times = []
        for _ in range(repeats):
            started = time.perf_counter()
            interpreted = run(source)
            interpreter_times.append(time.perf_counter() - started)
            if interpreted != expected:
                raise RuntimeError("Interpreter produced inconsistent output")

            started = time.perf_counter()
            native = subprocess.run([str(executable)], capture_output=True, text=True, check=True)
            native_times.append(time.perf_counter() - started)
            if native.stdout.splitlines() != expected:
                raise RuntimeError("Native executable output differs from interpreter")

    print(f"Platform: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"C compiler: {compiler}")
    print("Native flags: -O3 -march=native")
    print(f"Repeats: {repeats}")
    print(f"Native compile time: {compile_seconds * 1000:.2f} ms")
    print(f"Interpreter median: {statistics.median(interpreter_times) * 1000:.2f} ms")
    print(f"Native median: {statistics.median(native_times) * 1000:.2f} ms")
    print(f"Verified output: {expected[0]}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark FROST interpreter against its experimental native backend.")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1 or args.repeats > 100:
        parser.error("--repeats must be between 1 and 100")
    measure(args.repeats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
