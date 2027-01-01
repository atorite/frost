"""Project scaffolding for new FROST programs."""
from __future__ import annotations

import argparse
import re
import shutil
import tempfile
from pathlib import Path


def create_project(name: str, destination: str | Path = ".") -> Path:
    """Create a minimal, runnable FROST project without leaving partial output."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", name):
        raise ValueError("project name must start with a letter and contain only letters, numbers, '_' or '-'")

    parent = Path(destination)
    parent.mkdir(parents=True, exist_ok=True)
    root = parent / name
    if root.exists():
        raise FileExistsError(f"project directory already exists: {root}")

    staging = Path(tempfile.mkdtemp(prefix=f".{name}.", dir=parent))
    staged_project = staging / name
    try:
        staged_project.mkdir()
        (staged_project / "main.frost").write_text(
            'def main() {\n    language = "FROST"\n    print("Hello from " + language + "!")\n}\n\nmain()\n',
            encoding="utf-8",
        )
        (staged_project / "README.md").write_text(
            f"# {name}\n\nA small project written in FROST.\n\n"
            "## Run\n\n"
            "```sh\nfrost main.frost\n```\n\n"
            "## Check without running\n\n"
            "```sh\nfrost --check main.frost\n```\n",
            encoding="utf-8",
        )
        # Rename within the same parent directory so publication is atomic.
        staged_project.rename(root)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a new FROST project.")
    parser.add_argument("name", help="Project directory name")
    parser.add_argument("--directory", default=".", help="Parent directory (default: current directory)")
    args = parser.parse_args(argv)
    try:
        root = create_project(args.name, args.directory)
    except (OSError, ValueError) as error:
        parser.exit(1, f"FROST project error: {error}\n")
    print(f"Created FROST project at {root}")
    print(f"Next: cd {root} && frost main.frost")
    return 0
