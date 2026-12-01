"""Shared plumbing of the gate self-tests.

Violations are injected only into temporary copies of the repository, outside the working tree.
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GATES = REPO / "tests" / "Gates"

SOURCE_PROJECTS = (
    "CatBoost.Core",
    "CatBoost.Data",
    "CatBoost.Model",
    "CatBoost.Metrics",
    "CatBoost.Features",
    "CatBoost.Inference",
    "CatBoost.Training",
    "CatBoost.Training.Cpu",
    "CatBoost.Analysis",
    "CatBoost",
    "CatBoost.Cli",
    "CatBoost.ML",
)
OTHER_PROJECTS = (
    "tests/CatBoost.Tests/CatBoost.Tests.csproj",
    "tests/CatBoost.Conformance/CatBoost.Conformance.csproj",
    "benchmarks/CatBoost.Benchmarks/CatBoost.Benchmarks.csproj",
)

_NOT_COPIED = shutil.ignore_patterns(
    ".git", "bin", "obj", "node_modules", "__pycache__", "TestResults",
    ".vs", ".claude", ".agents", ".bmad-loop", "_bmad", "_bmad-output",
)

# "origin: severity code: message", the format of MSBuild and the compiler.
_DIAGNOSTIC = re.compile(r"(?:^|: )\s*(error|warning)(?: ([A-Z]+[0-9]+))?\s*:", re.MULTILINE)


def source_project(name: str) -> str:
    return f"src/{name}/{name}.csproj"


def run(command: list, cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    environment = dict(
        os.environ,
        DOTNET_CLI_UI_LANGUAGE="en",
        DOTNET_CLI_TELEMETRY_OPTOUT="1",
        DOTNET_NOLOGO="1",
        DOTNET_CLI_USE_MSBUILD_SERVER="0",
        MSBUILDDISABLENODEREUSE="1",
        UseSharedCompilation="false",
    )
    environment.update(env or {})
    return subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def dotnet_executable() -> str:
    found = shutil.which("dotnet")
    if found:
        return found
    local = Path.home() / ".dotnet" / "dotnet"
    if local.is_file():
        return str(local)
    raise RuntimeError("dotnet was not found: the gate self-tests need the SDK of global.json")


def dotnet(root: Path, *arguments: str) -> subprocess.CompletedProcess:
    """Runs restore, build or test with the classic console logger."""
    return run([dotnet_executable(), *arguments, "-tl:off"], root)


def python(script: Path, *arguments, env: dict | None = None) -> subprocess.CompletedProcess:
    return run([sys.executable, "-B", script, *arguments], script.parent, env)


def output_of(result: subprocess.CompletedProcess) -> str:
    return result.stdout + result.stderr


def diagnostics(output: str) -> set:
    """All (severity, code) pairs of a build output; the code is empty when there is none."""
    return {(match[1], match[2] or "") for match in _DIAGNOSTIC.finditer(output)}


def write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def add_to_project(root: Path, project: str, xml: str) -> None:
    path = root / project
    text = path.read_text(encoding="utf-8-sig")
    head, closing, tail = text.rpartition("</Project>")
    if not closing:
        raise AssertionError(f"{project} has no closing </Project>")
    path.write_text(f"{head}{xml}\n{closing}{tail}", encoding="utf-8", newline="\n")


@contextmanager
def injected(root: Path, files: dict | None = None, project_xml: dict | None = None):
    """Adds files and project items to a copy and reverts them, so the copy can be reused."""
    originals = {project: (root / project).read_bytes() for project in project_xml or {}}
    created = []
    try:
        for relative, text in (files or {}).items():
            if (root / relative).exists():
                raise AssertionError(f"{relative} already exists")
            created.append(write(root, relative, text))
        for project, xml in (project_xml or {}).items():
            add_to_project(root, project, xml)
        yield
    finally:
        for path in created:
            path.unlink()
        for project, content in originals.items():
            (root / project).write_bytes(content)


def snapshot(root: Path) -> dict:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


def copy_repository(destination: Path) -> Path:
    shutil.copytree(REPO, destination, ignore=_NOT_COPIED, symlinks=True)
    return destination


def temporary_directory(add_cleanup) -> Path:
    directory = tempfile.TemporaryDirectory(prefix="catboost-gates-")
    add_cleanup(directory.cleanup)
    path = Path(directory.name).resolve()
    if path.is_relative_to(REPO):
        raise AssertionError("temporary copies must be outside the working tree")
    return path


class GateTestCase(unittest.TestCase):
    maxDiff = None

    def make_directory(self) -> Path:
        return temporary_directory(self.addCleanup)

    def make_repository(self) -> Path:
        return copy_repository(self.make_directory() / "repo")

    def assert_exit(self, expected: int, result: subprocess.CompletedProcess) -> None:
        self.assertEqual(
            expected,
            result.returncode,
            f"command: {result.args}\n{output_of(result)[-6000:]}",
        )
