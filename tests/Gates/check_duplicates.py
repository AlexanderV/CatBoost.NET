#!/usr/bin/env python3
"""Fails when C# code under src/ contains a copy-pasted block.

Contract (command line, inputs, output, exit codes): tests/Gates/README.md.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_CANNOT_CHECK = 2

# Decision of the product owner (2026-12-01).
MIN_TOKENS = 50
MIN_LINES = 5

GATES = Path(__file__).resolve().parent
GENERATED_DIRECTORIES = {"bin", "obj"}
# The prefix of the comments that make jscpd skip code, and a replacement that keeps lines and columns.
IGNORE_MARKER = b"jscpd:ignore"
DISARMED_MARKER = b"jscpd_ignore"


class CannotCheck(Exception):
    pass


def find_sources(root: Path) -> list[Path]:
    """All *.cs under <root>/src outside bin/ and obj/, as paths relative to the root."""
    source_directory = root / "src"
    if not source_directory.is_dir():
        raise CannotCheck(f"there is no src directory under {root}")
    sources = [
        path.relative_to(root)
        for path in sorted(source_directory.rglob("*.cs"))
        if path.is_file()
        and not GENERATED_DIRECTORIES.intersection(path.relative_to(source_directory).parts[:-1])
    ]
    if not sources:
        raise CannotCheck(f"there are no *.cs files under src of {root}")
    return sources


def jscpd_command() -> list[str]:
    """The pinned jscpd installed beside this script; never one from PATH or from the checked root."""
    modules = GATES / "node_modules"
    launcher = modules / "jscpd" / "run-jscpd.js"
    install = "run `npm ci --prefix tests/Gates`"
    if not launcher.is_file() or not any(modules.glob("jscpd-*/bin/jscpd*")):
        raise CannotCheck(f"jscpd is not installed in {modules}: {install}")
    try:
        pinned = json.loads((GATES / "package.json").read_text(encoding="utf-8"))["devDependencies"]["jscpd"]
        installed = json.loads((modules / "jscpd" / "package.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CannotCheck(f"the version of jscpd cannot be read: {error}") from error
    if installed != pinned:
        raise CannotCheck(f"jscpd {installed} is installed instead of the pinned {pinned}: {install}")
    node = shutil.which("node")
    if node is None:
        raise CannotCheck("node was not found, jscpd cannot run")
    return [node, str(launcher)]


def run_jscpd(command: list[str], root: Path, sources: list[Path], work: Path) -> list[dict]:
    """Runs jscpd on a copy of the sources, so that no ignore or config file of the root applies."""
    tree = work / "tree"
    for source in sources:
        target = tree / source
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((root / source).read_bytes().replace(IGNORE_MARKER, DISARMED_MARKER))
    config = work / "config.json"
    config.write_text("{}\n", encoding="utf-8")
    report_directory = work / "report"
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("JSCPD_", "NODE_"))
    }
    result = subprocess.run(
        [
            *command,
            "--config", str(config),
            "--format", "csharp",
            # Comments are not code: a shared file header is not a clone, and comments cannot hide one.
            "--mode", "weak",
            "--min-tokens", str(MIN_TOKENS),
            "--min-lines", str(MIN_LINES),
            # The default of 1 MB would silently skip large files.
            "--max-size", "1000mb",
            "--no-gitignore",
            "--reporters", "json",
            "--output", str(report_directory),
            "--silent",
            "src",
        ],
        cwd=tree,
        env=environment,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        detail = " ".join((result.stderr or result.stdout).split())[-500:]
        raise CannotCheck(f"jscpd failed with exit code {result.returncode}: {detail}")
    try:
        report = json.loads((report_directory / "jscpd-report.json").read_text(encoding="utf-8"))
        return report["duplicates"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CannotCheck(f"the report of jscpd cannot be read: {error}") from error


def place(file: dict) -> str:
    # jscpd names files relative to the scanned directory.
    return f"src/{Path(file['name']).as_posix()}:{file['start']}-{file['end']}"


def find_clones(root: Path) -> list[str]:
    sources = find_sources(root)
    command = jscpd_command()
    with tempfile.TemporaryDirectory(prefix="catboost-duplicates-") as work:
        duplicates = run_jscpd(command, root, sources, Path(work))
    return sorted(
        f"duplicate: {place(clone['firstFile'])} {place(clone['secondFile'])}" for clone in duplicates
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Duplicate code gate for src/.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="repository root to check (default: the repository of this script)",
    )
    arguments = parser.parse_args(argv)
    try:
        clones = find_clones(arguments.root.resolve())
    except (CannotCheck, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CANNOT_CHECK
    if clones:
        print("\n".join(clones), file=sys.stderr)
        return EXIT_VIOLATIONS
    print("check_duplicates: ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
