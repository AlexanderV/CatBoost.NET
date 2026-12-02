#!/usr/bin/env python3
"""Generates registry/upstream-tests.json: every test of the pinned upstream CatBoost sources.

Contract: tests/TestSpecs/GATE-TESTREG-001.md; format and commands: registry/README.md.
The tests are read from catboost/, library/ and util/ (contrib/ is out of scope). Without
--source the sources are copied from the reference image. Python 3.12 standard library only.

Exit codes: 0 written, 2 cannot generate (error: ...).
"""

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_OK = 0
EXIT_CANNOT_GENERATE = 2

SHA = "b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"
IMAGE = "catboost-reference:v1.2.10"
IMAGE_SOURCE = "/opt/catboost-reference/src"
ROOTS = ("catboost", "library", "util")
DEFAULT_OUT = Path(__file__).resolve().parent / "upstream-tests.json"
ACCEPTANCE = ("Ported 1:1 per AD-20: the same scenario, inputs and exact expected values "
              "taken from the reference.")

CPP_SUFFIXES = (".cpp", ".cc", ".cxx", ".h", ".hpp")
JVM_SUFFIXES = (".java", ".scala")
SUITE_MACROS = {"Y_UNIT_TEST_SUITE", "Y_UNIT_TEST_SUITE_F", "UNIT_TEST_SUITE", "UNIT_TEST_SUITE_DEMANGLE"}
MEMBER_MACROS = {"Y_UNIT_TEST", "Y_UNIT_TEST_F", "UNIT_TEST", "UNIT_TEST_EXCEPTION"}
PAIR_MACROS = {"TEST", "TEST_F", "TEST_P", "TYPED_TEST"}
CPP_MACRO = re.compile(r"^\s*(" + "|".join(sorted(SUITE_MACROS | MEMBER_MACROS | PAIR_MACROS,
                                                  key=len, reverse=True)) + r")\s*\(")


class CannotGenerate(Exception):
    pass


def strip_cpp(text: str) -> str:
    """Blanks comments (keeping line breaks); string and character literals stay as they are."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            while i < n and text[i] != "\n":
                i += 1
        elif two == "/*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("\n" * text.count("\n", i, end))
            i = end
        elif c == '"':
            j = i + 1
            while j < n and text[j] not in '"\n':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif c == "'" and not (i > 0 and text[i - 1].isalnum()):
            j = i + 1
            while j < n and text[j] not in "'\n":
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def macro_arguments(lines: list, index: int) -> list:
    """Top-level arguments of the macro call that starts on lines[index]."""
    joined = " ".join(lines[index:index + 6])
    start = joined.index("(") + 1
    depth, args, current = 1, [], []
    for c in joined[start:]:
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        if c == "," and depth == 1:
            args.append("".join(current).strip())
            current = []
        else:
            current.append(c)
    args.append("".join(current).strip())
    return args


def cpp_tests(text: str) -> list:
    lines = strip_cpp(text).splitlines()
    suite = "Global"
    found = []
    for index, line in enumerate(lines):
        match = CPP_MACRO.match(line)
        if not match:
            continue
        macro = match.group(1)
        args = macro_arguments(lines, index)
        if macro in SUITE_MACROS:
            suite = args[0]
        elif macro in MEMBER_MACROS:
            found.append(f"{suite}::{args[0]}")
        elif len(args) >= 2:
            found.append(f"{args[0]}::{args[1]}")
    return found


def pytest_tests(text: str) -> list:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return pytest_tests_unparsable(text)
    found = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            found.append(node.name)
        elif isinstance(node, ast.ClassDef):
            found.extend(f"{node.name}::{member.name}" for member in node.body
                         if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                         and member.name.startswith("test"))
    return found


def pytest_tests_unparsable(text: str) -> list:
    """Python 2 files that ast cannot parse: the same rule read from the indentation."""
    found, current = [], None
    for line in text.splitlines():
        top = re.match(r"(?:async\s+)?def\s+(test\w*)", line)
        cls = re.match(r"class\s+(\w+)", line)
        member = re.match(r"    (?:async\s+)?def\s+(test\w*)", line)
        if top:
            found.append(top.group(1))
            current = None
        elif cls:
            current = cls.group(1)
        elif member and current:
            found.append(f"{current}::{member.group(1)}")
        elif line[:1] not in ("", " ", "\t", "#", ")", "@"):
            current = None
    return found


def jvm_tests(text: str) -> list:
    found, owner, pending = [], "", False
    for line in text.splitlines():
        stripped = line.strip()
        declared = re.match(r"(?:[\w@()\s]*?\b)?(?:class|object|trait)\s+(\w+)", stripped)
        if declared and not pending:
            owner = declared.group(1)
        if re.match(r"@(?:org\.junit\.)?Test\b", stripped):
            pending = True
            stripped = re.sub(r"^@(?:org\.junit\.)?Test\b(\([^)]*\))?", "", stripped).strip()
            if not stripped:
                continue
        if pending:
            if not stripped or stripped.startswith(("@", "//", "/*", "*")):
                continue
            name = re.search(r"\bdef\s+(\w+)", stripped) or re.search(r"(\w+)\s*\(", stripped)
            if name:
                found.append(f"{owner}::{name.group(1)}")
                pending = False
    return found


def r_tests(text: str) -> list:
    found = []
    for line in text.splitlines():
        match = re.match(r"\s*test_that\(\s*(\"|')(.*?)\1", line)
        if match:
            found.append("_".join(match.group(2).split()))
    return found


def rust_tests(text: str) -> list:
    found, pending = [], False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#[test]"):
            pending = True
        elif pending:
            name = re.match(r"(?:pub\s+)?(?:async\s+)?fn\s+(\w+)", stripped)
            if name:
                found.append(name.group(1))
                pending = False
            elif not stripped.startswith(("#[", "//")):
                pending = False
    return found


def dotnet_tests(text: str) -> list:
    found, owner, pending = [], "", False
    for line in text.splitlines():
        stripped = line.strip()
        declared = re.search(r"\bclass\s+(\w+)", stripped)
        if declared:
            owner = declared.group(1)
        if re.match(r"\[(?:TestMethod|Test|Fact|Theory)\b", stripped):
            pending = True
        elif pending:
            name = re.search(r"(\w+)\s*\(", stripped)
            if name and not stripped.startswith("["):
                found.append(f"{owner}::{name.group(1)}")
                pending = False
    return found


def js_tests(text: str) -> list:
    return [m.group(1) for m in re.finditer(r"^(?:export\s+)?(?:async\s+)?function\s+(test\w*)\s*\(",
                                            text, re.MULTILINE)]


def classify(relative: str):
    """(kind, extractor) of a file, or None when the file holds no tests by naming."""
    name = relative.rsplit("/", 1)[-1]
    if relative.endswith(CPP_SUFFIXES):
        return "cpp", cpp_tests
    if relative.endswith(".py") and (name == "test.py" or name.startswith("test_")
                                     or name.endswith("_test.py")):
        return "pytest", pytest_tests
    if relative.endswith(JVM_SUFFIXES):
        return "jvm", jvm_tests
    if name.endswith((".R", ".r")) and name.startswith("test"):
        return "r", r_tests
    if relative.endswith(".rs"):
        return "rust", rust_tests
    if relative.endswith(".cs"):
        return "dotnet", dotnet_tests
    if relative.endswith((".ts", ".js")) and "/tests/" in relative:
        return "js", js_tests
    return None


def sanitized(stem: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", stem.upper())
    return cleaned if cleaned[:1].isalpha() else "T" + cleaned


def collect(source: Path) -> list:
    """[(relative path, kind, [test names])] in path order, only files that hold tests."""
    files = []
    for root in ROOTS:
        base = source / root
        if base.is_dir():
            files.extend(p for p in base.rglob("*") if p.is_file())
    result = []
    for path in sorted(files, key=lambda p: p.relative_to(source).as_posix()):
        relative = path.relative_to(source).as_posix()
        classified = classify(relative)
        if classified is None:
            continue
        kind, extract = classified
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            raise CannotGenerate(f"cannot read {relative}: {error}") from error
        names = extract(text)
        if names:
            result.append((relative, kind, names))
    return result


def build_entries(found: list) -> list:
    """Entries with IDs AREA-NAME-NNN: AREA is the upstream top directory, NAME the file stem."""
    owners, counters, entries = {}, {}, []
    for relative, kind, names in found:
        area = sanitized(relative.split("/", 1)[0])
        base = sanitized(relative.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        name, suffix = base, 1
        while owners.setdefault((area, name), relative) != relative or \
                counters.get((area, name), 0) + len(names) > 999:
            suffix += 1
            name = f"{base}{suffix}"
        seen = set()
        for test in names:
            test_id = f"{relative}::{test}"
            if test_id in seen:
                continue
            seen.add(test_id)
            counters[(area, name)] = counters.get((area, name), 0) + 1
            entries.append({
                "id": f"{area}-{name}-{counters[(area, name)]:03d}",
                "upstream_test_id": test_id,
                "kind": kind,
                "source": {"sha": SHA, "path": relative},
                "csharp_counterpart": None,
                "platform": "any",
                "tests": [],
                "status": "not-ported",
                "acceptance_criterion": ACCEPTANCE,
                "unfit_rationale": None,
            })
    return entries


def copy_from_image(target: Path) -> None:
    try:
        producer = subprocess.Popen(
            ["docker", "run", "--rm", IMAGE, "tar", "-C", IMAGE_SOURCE, "-cf", "-", *ROOTS],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        extractor = subprocess.run(["tar", "-C", str(target), "-xf", "-"], stdin=producer.stdout,
                                   capture_output=True, check=False)
        producer.stdout.close()
        errors = producer.stderr.read().decode(errors="replace")
        code = producer.wait()
    except OSError as error:
        raise CannotGenerate(f"source: cannot run docker for image {IMAGE}: {error}") from error
    if code != 0 or extractor.returncode != 0:
        raise CannotGenerate(f"source: cannot copy sources from image {IMAGE}: {errors.strip()}")


def generate(source: Path) -> dict:
    if not source.is_dir():
        raise CannotGenerate(f"source directory {source} does not exist")
    found = collect(source)
    if not found:
        raise CannotGenerate(f"no tests found in source {source}")
    return {"schema_version": 1, "source_sha": SHA, "entries": build_entries(found)}


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, help="upstream root; default: copied from the image")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    try:
        if args.source is not None:
            registry = generate(args.source)
        else:
            with tempfile.TemporaryDirectory() as temp:
                copy_from_image(Path(temp))
                registry = generate(Path(temp))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (CannotGenerate, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CANNOT_GENERATE
    print(f"inventory_upstream_tests: wrote {len(registry['entries'])} tests to {args.out}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
