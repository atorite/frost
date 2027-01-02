"""Command-line entry point for the experimental FROST-to-C compiler."""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .c_backend import CodegenError, generate_c
from .frost import FrostError, __version__
from .ir import parse_to_ir
from .ir_analysis import analyze, call_graph
from .ir_format import format_ir
from .typecheck import StaticTypeError


def _validate_output_path(source_path: Path, output_path: Path) -> None:
    """Prevent a build from replacing the source file it reads."""
    if source_path.resolve() == output_path.resolve():
        raise ValueError("output path must be different from the FROST source path")


def _write_text_atomically(output_path: Path, content: str) -> None:
    """Publish generated text only after the complete file has been written."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(content)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        temporary_path.replace(output_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def emit_c_file(source_path: str | Path, output_path: str | Path | None = None) -> Path:
    """Generate portable C source without requiring a local C compiler."""
    source_path = Path(source_path)
    output_path = Path(output_path) if output_path is not None else source_path.with_suffix(".c")
    _validate_output_path(source_path, output_path)
    generated = generate_c(source_path.read_text(encoding="utf-8"))
    _write_text_atomically(output_path, generated)
    return output_path


def compile_file(
    source_path: str | Path,
    output_path: str | Path | None = None,
    compiler: str | None = None,
    optimization_level: str = "3",
    native_cpu: bool = False,
) -> Path:
    if optimization_level not in {"0", "1", "2", "3", "s"}:
        raise ValueError("optimization_level must be one of: 0, 1, 2, 3, s")
    source_path = Path(source_path)
    output_path = Path(output_path) if output_path is not None else source_path.with_suffix(".exe" if os.name == "nt" else "")
    _validate_output_path(source_path, output_path)
    compiler_path = compiler or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not compiler_path:
        raise RuntimeError("No C compiler found. Install GCC or Clang and ensure it is on PATH.")
    source = source_path.read_text(encoding="utf-8")
    generated = generate_c(source)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Build beside the destination so the final rename is atomic on the same filesystem.
    with tempfile.TemporaryDirectory(prefix=".frost-build-", dir=output_path.parent) as temporary:
        build_dir = Path(temporary)
        c_path = build_dir / "program.c"
        # MinGW/GCC on Windows appends .exe when the -o path has no
        # executable suffix. Name the staged artifact accordingly so the
        # atomic publish step moves the file the compiler actually produced.
        temporary_output = build_dir / ("program.exe" if os.name == "nt" else "program")
        c_path.write_text(generated, encoding="utf-8")
        command = [compiler_path, "-std=c11", "-pedantic-errors", f"-O{optimization_level}"]
        if native_cpu:
            command.append("-march=native")
        command.extend(["-Wall", "-Wextra", str(c_path)])
        # POSIX toolchains keep libm separate; sqrt and other math calls need it
        # after the generated source so static linkers resolve the symbols.
        if os.name != "nt":
            command.append("-lm")
        command.extend(["-o", str(temporary_output)])
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            details = result.stderr.strip() or result.stdout.strip() or "C compiler failed"
            raise RuntimeError(details)
        if not temporary_output.is_file():
            raise RuntimeError("C compiler reported success but did not create the expected executable")
        temporary_output.replace(output_path)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile a typed FROST program to C or a native executable.")
    parser.add_argument("source", help="Input .frost source file")
    parser.add_argument("--version", action="version", version=f"FROST compiler {__version__}")
    parser.add_argument("-o", "--output", help="Output C file (with --emit-c) or executable path")
    parser.add_argument("--cc", help="C compiler executable (defaults to cc, clang, or gcc)")
    parser.add_argument("--opt-level", choices=("0", "1", "2", "3", "s"), help="Native optimization level (default: 3)")
    parser.add_argument("--native-cpu", action="store_true", help="Tune the executable for the build machine; may reduce portability")
    parser.add_argument("--check", action="store_true", help="Parse and statically check source without building")
    parser.add_argument("--check-native", action="store_true", help="Check native backend support without invoking a C compiler")
    parser.add_argument("--emit-c", action="store_true", help="Write generated C source without compiling it")
    parser.add_argument("--dump-ir", action="store_true", help="Print a readable representation of the lowered IR")
    parser.add_argument("--dump-ir-stats", action="store_true", help="Print structural metrics for the lowered IR")
    parser.add_argument("--dump-call-graph", action="store_true", help="Print direct function calls found in the lowered IR")
    args = parser.parse_args()
    try:
        inspection_requested = args.check or args.check_native or args.emit_c or args.dump_ir or args.dump_ir_stats or args.dump_call_graph
        if args.check and (args.check_native or args.emit_c or args.dump_ir or args.dump_ir_stats or args.dump_call_graph):
            raise ValueError("--check cannot be combined with --check-native, --emit-c, or IR inspection options")
        if args.check_native and (args.emit_c or args.dump_ir or args.dump_ir_stats or args.dump_call_graph):
            raise ValueError("--check-native cannot be combined with --emit-c or IR inspection options")
        if args.emit_c and (args.dump_ir or args.dump_ir_stats or args.dump_call_graph):
            raise ValueError("--emit-c cannot be combined with IR inspection options")
        if (args.check or args.check_native or args.dump_ir or args.dump_ir_stats or args.dump_call_graph) and (
            args.output or args.cc or args.opt_level or args.native_cpu
        ):
            raise ValueError("build-only options (--output, --cc, --opt-level, --native-cpu) cannot be used with check or inspection modes")
        if args.emit_c and (args.cc or args.opt_level or args.native_cpu):
            raise ValueError("--cc, --opt-level, and --native-cpu apply only to native executable builds")
        if args.check:
            parse_to_ir(Path(args.source).read_text(encoding="utf-8"))
            print(f"FROST source check passed: {args.source}")
            return 0
        if args.check_native:
            generate_c(Path(args.source).read_text(encoding="utf-8"))
            print(f"FROST native backend check passed: {args.source}")
            return 0
        if args.dump_ir or args.dump_ir_stats or args.dump_call_graph:
            program = parse_to_ir(Path(args.source).read_text(encoding="utf-8"))
            if args.dump_ir:
                print(format_ir(program))
            if args.dump_ir_stats:
                metrics = analyze(program)
                print(f"Functions: {metrics.function_count}")
                print(f"Statements: {metrics.statement_count}")
                print(f"Expressions: {metrics.expression_count}")
                print(f"Maximum expression depth: {metrics.maximum_expression_depth}")
                print("Expression operations: " + ", ".join(f"{name}={count}" for name, count in metrics.expression_ops))
                print("Statement operations: " + ", ".join(f"{name}={count}" for name, count in metrics.statement_ops))
            if args.dump_call_graph:
                for name, callees in call_graph(program).edges:
                    targets = ", ".join(callees) if callees else "(no calls)"
                    print(f"{name} -> {targets}")
                recursive = call_graph(program).recursive_components()
                if recursive:
                    rendered = "; ".join("(" + ", ".join(group) + ")" for group in recursive)
                    print(f"Recursive components: {rendered}")
            return 0
        if args.emit_c:
            output = emit_c_file(args.source, args.output)
            action = "Generated"
        else:
            output = compile_file(args.source, args.output, args.cc, args.opt_level or "3", args.native_cpu)
            action = "Built"
    except (OSError, ValueError, FrostError, StaticTypeError, CodegenError, RuntimeError) as error:
        parser.exit(1, f"FROST compiler error: {error}\n")
    print(f"{action} {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
