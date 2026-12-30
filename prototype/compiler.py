"""Command-line entry point for the experimental FROST-to-C compiler."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from .c_backend import CodegenError, generate_c
from .frost import FrostError, __version__


def emit_c_file(source_path: str | Path, output_path: str | Path | None = None) -> Path:
    """Generate portable C source without requiring a local C compiler."""
    source_path = Path(source_path)
    output_path = Path(output_path) if output_path is not None else source_path.with_suffix(".c")
    generated = generate_c(source_path.read_text(encoding="utf-8"))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(generated, encoding="utf-8")
    return output_path


def compile_file(source_path: str | Path, output_path: str | Path | None = None, compiler: str | None = None) -> Path:
    source_path = Path(source_path)
    output_path = Path(output_path) if output_path is not None else source_path.with_suffix("")
    compiler_path = compiler or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not compiler_path:
        raise RuntimeError("No C compiler found. Install GCC or Clang and ensure it is on PATH.")
    source = source_path.read_text(encoding="utf-8")
    generated = generate_c(source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="frost-build-") as temporary:
        c_path = Path(temporary) / "program.c"
        c_path.write_text(generated, encoding="utf-8")
        result = subprocess.run(
            [compiler_path, "-std=c11", "-O2", "-Wall", "-Wextra", str(c_path), "-o", str(output_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            details = result.stderr.strip() or result.stdout.strip() or "C compiler failed"
            raise RuntimeError(details)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile a typed FROST program to C or a native executable.")
    parser.add_argument("source", help="Input .frost source file")
    parser.add_argument("--version", action="version", version=f"FROST compiler {__version__}")
    parser.add_argument("-o", "--output", help="Output C file (with --emit-c) or executable path")
    parser.add_argument("--cc", help="C compiler executable (defaults to cc, clang, or gcc)")
    parser.add_argument("--emit-c", action="store_true", help="Write generated C source without compiling it")
    args = parser.parse_args()
    try:
        if args.emit_c:
            output = emit_c_file(args.source, args.output)
            action = "Generated"
        else:
            output = compile_file(args.source, args.output, args.cc)
            action = "Built"
    except (OSError, FrostError, CodegenError, RuntimeError) as error:
        parser.exit(1, f"FROST compiler error: {error}\n")
    print(f"{action} {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
