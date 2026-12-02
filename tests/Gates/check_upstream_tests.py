#!/usr/bin/env python3
"""Fails when registry/upstream-tests.json does not list every test of the upstream sources.

Contract: tests/TestSpecs/GATE-TESTREG-001.md; format and command: registry/README.md.
The tests are counted here from the sources by whole-file regular expressions; the generator
registry/inventory_upstream_tests.py uses a different method (a line scanner and ast), and this
script does not import it. Python 3.12 standard library only.

Exit codes: 0 complete, 1 violations (one per line), 2 cannot check (error: ...).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_CANNOT_CHECK = 2

SHA = "b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"
IMAGE = "catboost-reference:v1.2.10"
IMAGE_SOURCE = "/opt/catboost-reference/src"
ROOTS = ("catboost", "library", "util")
REGISTRY = "registry/upstream-tests.json"
EXCEPTIONS = "registry/exceptions.json"
REQUIRED = ("id", "upstream_test_id", "kind", "source", "csharp_counterpart", "platform",
            "tests", "status", "acceptance_criterion", "unfit_rationale")
STATUSES = ("not-ported", "ported", "unfit-proposed", "unfit")
ID_PATTERN = re.compile(r"^[A-Z][A-Z0-9]*-[A-Z][A-Z0-9]*-[0-9]{3}$")


class CannotCheck(Exception):
    pass


# ---- independent count of the tests in the sources -------------------------------------------

_COMMENTS = re.compile(r"""//[^\n]*|/\*.*?\*/|("(?:\\.|[^"\\\n])*")|('(?:\\.|[^'\\\n])*')""", re.S)
_SUITES = r"Y_UNIT_TEST_SUITE_F|Y_UNIT_TEST_SUITE|UNIT_TEST_SUITE_DEMANGLE|UNIT_TEST_SUITE"
_MEMBERS = r"Y_UNIT_TEST_F|Y_UNIT_TEST|UNIT_TEST_EXCEPTION|UNIT_TEST"
_PAIRS = r"TEST_F|TEST_P|TYPED_TEST|TEST"
_NAME = r"[\w#]+(?:\([^()]*\))?"
_CPP = re.compile(
    rf"^[ \t]*(?:(?P<suite>{_SUITES})\s*\(\s*(?P<suite_name>{_NAME})"
    rf"|(?P<member>{_MEMBERS})\s*\(\s*(?P<member_name>{_NAME})"
    rf"|(?P<pair>{_PAIRS})\s*\(\s*(?P<first>{_NAME})\s*,\s*(?P<second>{_NAME})\s*[,)])",
    re.M)


def _blank_comments(text: str) -> str:
    def keep(match):
        return match.group(0) if match.group(1) or match.group(2) else "\n" * match.group(0).count("\n")
    return _COMMENTS.sub(keep, text)


def _count_cpp(text: str) -> list:
    suite, found = "Global", []
    for m in _CPP.finditer(_blank_comments(text)):
        if m.group("suite"):
            suite = m.group("suite_name")
        elif m.group("member"):
            found.append(f"{suite}::{m.group('member_name')}")
        else:
            found.append(f"{m.group('first')}::{m.group('second')}")
    return found


def _count_pytest(text: str) -> list:
    found, owner = [], None
    for m in re.finditer(r"^(?P<ind>[ ]*)(?:(?:async\s+)?def\s+(?P<fn>\w+)|class\s+(?P<cls>\w+))"
                         r"|^(?P<other>[^\s#)@].*)", text, re.M):
        if m.group("other"):
            owner = None
        elif m.group("cls") and m.group("ind") == "":
            owner = m.group("cls")
        elif m.group("fn") and m.group("fn").startswith("test"):
            if m.group("ind") == "":
                found.append(m.group("fn"))
            elif m.group("ind") == "    " and owner:
                found.append(f"{owner}::{m.group('fn')}")
        if m.group("fn") and m.group("ind") == "":
            owner = None
    return found


_JVM = re.compile(
    r"(?P<owner>\b(?:class|object|trait)\s+(?P<owner_name>\w+))"
    r"|@(?:org\.junit\.)?Test\b(?:\([^)]*\))?(?:\s|@\w+(?:\([^)]*\))?|//[^\n]*)*?"
    r"(?:\bdef\s+(?P<scala>\w+)|(?:[^\n;{}()@=]*\s)?(?P<java>\w+)\s*\()")


def _count_jvm(text: str) -> list:
    owner, found = "", []
    for m in _JVM.finditer(text):
        if m.group("owner"):
            owner = m.group("owner_name")
        else:
            found.append(f"{owner}::{m.group('scala') or m.group('java')}")
    return found


def _count_r(text: str) -> list:
    return ["_".join(m.group(2).split())
            for m in re.finditer(r"^\s*test_that\(\s*([\"'])(.*?)\1", text, re.M)]


def _count_rust(text: str) -> list:
    return re.findall(r"^\s*#\[test\]\s*(?:#\[[^\n]*\]\s*)*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)", text, re.M)


def _count_dotnet(text: str) -> list:
    owner, found = "", []
    for m in re.finditer(r"\bclass\s+(?P<c>\w+)|^\s*\[(?:TestMethod|Test|Fact|Theory)\b[^\n]*\]"
                         r"\s*(?:\[[^\n]*\]\s*)*[^\n(]*?(?P<m>\w+)\s*\(", text, re.M):
        if m.group("c"):
            owner = m.group("c")
        else:
            found.append(f"{owner}::{m.group('m')}")
    return found


def _count_js(text: str) -> list:
    return re.findall(r"^(?:export\s+)?(?:async\s+)?function\s+(test\w*)\s*\(", text, re.M)


def _counter_for(path: str):
    leaf = path.rsplit("/", 1)[-1]
    if path.endswith((".cpp", ".cc", ".cxx", ".h", ".hpp")):
        return "cpp", _count_cpp
    if leaf.endswith(".py") and (leaf in ("test.py",) or leaf.startswith("test_") or leaf.endswith("_test.py")):
        return "pytest", _count_pytest
    if path.endswith((".java", ".scala")):
        return "jvm", _count_jvm
    if leaf.startswith("test") and leaf.endswith((".R", ".r")):
        return "r", _count_r
    if path.endswith(".rs"):
        return "rust", _count_rust
    if path.endswith(".cs"):
        return "dotnet", _count_dotnet
    if path.endswith((".ts", ".js")) and "/tests/" in path:
        return "js", _count_js
    return None


def count_source(source: Path) -> dict:
    """{upstream test id: kind} of everything under catboost/, library/ and util/ (not contrib/)."""
    counted = {}
    for root in ROOTS:
        for directory, _, names in os.walk(source / root):
            for leaf in names:
                full = Path(directory) / leaf
                relative = full.relative_to(source).as_posix()
                chosen = _counter_for(relative)
                if chosen is None:
                    continue
                kind, count = chosen
                try:
                    text = full.read_text(encoding="utf-8", errors="replace")
                except OSError as error:
                    raise CannotCheck(f"cannot read source file {relative}: {error}") from error
                for test in count(text):
                    counted[f"{relative}::{test}"] = kind
    return counted


# ---- registry and approvals --------------------------------------------------------------------

def read_json(path: Path, label: str):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise CannotCheck(f"{label} cannot be read: {error}") from error
    except ValueError as error:
        raise CannotCheck(f"{label} is not valid JSON: {error}") from error


def load_registry(root: Path) -> list:
    registry = read_json(root / REGISTRY, REGISTRY)
    if not isinstance(registry, dict) or not isinstance(registry.get("entries"), list):
        raise CannotCheck(f"{REGISTRY} does not match the expected format: no 'entries' list")
    if registry.get("schema_version") != 1:
        raise CannotCheck(f"{REGISTRY} has an unsupported schema_version")
    if registry.get("source_sha") != SHA:
        raise CannotCheck(f"{REGISTRY} source_sha is not the pinned sha {SHA}")
    if not registry["entries"]:
        raise CannotCheck(f"{REGISTRY} has no entries")
    if not all(isinstance(entry, dict) for entry in registry["entries"]):
        raise CannotCheck(f"{REGISTRY} has an entry that is not an object")
    return registry["entries"]


def approved_units(root: Path) -> set:
    exceptions = read_json(root / EXCEPTIONS, EXCEPTIONS)
    try:
        return {e["unit"] for e in exceptions["entries"] if e.get("approval")}
    except (KeyError, TypeError, AttributeError) as error:
        raise CannotCheck(f"{EXCEPTIONS} does not match the expected format: {error!r}") from error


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
        raise CannotCheck(f"source is missing: cannot run docker for image {IMAGE}: {error}") from error
    if code != 0 or extractor.returncode != 0:
        raise CannotCheck(f"source is missing: cannot copy sources from image {IMAGE}: {errors.strip()}")


# ---- checks ------------------------------------------------------------------------------------

def label(entry: dict, index: int) -> str:
    value = entry.get("upstream_test_id") or entry.get("id")
    return value if isinstance(value, str) and value.strip() and " " not in value else f"entry#{index}"


def check_entries(entries: list, root: Path) -> list:
    violations, seen_ids, seen_tests = [], set(), set()
    approved = None
    for index, entry in enumerate(entries):
        name = label(entry, index)
        for field in REQUIRED:
            if field not in entry:
                violations.append(f"violation: missing-field: {name} {field}")
        if "id" in entry:
            if not isinstance(entry["id"], str) or not ID_PATTERN.match(entry["id"]):
                violations.append(f"violation: bad-id: {name}")
            elif entry["id"] in seen_ids:
                violations.append(f"violation: duplicate-id: {name}")
            seen_ids.add(entry["id"] if isinstance(entry["id"], str) else None)
        test = entry.get("upstream_test_id")
        if isinstance(test, str):
            if test in seen_tests:
                violations.append(f"violation: duplicate-id: {name}")
            seen_tests.add(test)
        if "source" in entry:
            source = entry["source"]
            path = test.split("::")[0] if isinstance(test, str) else None
            if not (isinstance(source, dict) and source.get("sha") == SHA
                    and (path is None or source.get("path") == path)):
                violations.append(f"violation: bad-source: {name}")
        if "status" not in entry:
            continue
        status = entry["status"]
        rationale = entry.get("unfit_rationale")
        if status not in STATUSES or (status == "ported" and not entry.get("csharp_counterpart")):
            violations.append(f"violation: bad-status: {name}")
        if status in ("unfit-proposed", "unfit") and not (isinstance(rationale, str) and rationale.strip()):
            violations.append(f"violation: rationale-missing: {name}")
        if status == "unfit":
            if approved is None:
                approved = approved_units(root)
            if entry.get("id") not in approved:
                violations.append(f"violation: unfit-not-approved: {name}")
    return violations


def check_against_source(entries: list, counted: dict) -> list:
    violations = []
    registered = {e["upstream_test_id"]: e.get("kind") for e in entries
                  if isinstance(e.get("upstream_test_id"), str)}
    for test in sorted(set(counted) - set(registered)):
        violations.append(f"violation: missing-test: {test}")
    for test in sorted(set(registered) - set(counted)):
        violations.append(f"violation: stale-entry: {test}")
    for test in sorted(set(registered) & set(counted)):
        if "kind" in next(e for e in entries if e.get("upstream_test_id") == test) \
                and registered[test] != counted[test]:
            violations.append(f"violation: bad-kind: {test}")
    return violations


def print_counts(entries: list, counted: dict) -> None:
    from_source = Counter(counted.values())
    from_registry = Counter(e.get("kind") for e in entries)
    for kind in sorted(set(from_source) | set(from_registry), key=str):
        print(f"{kind}: source {from_source[kind]}, registry {from_registry[kind]}")


def run(args) -> int:
    root = args.root.resolve()
    temp = None
    try:
        if args.source is not None:
            source = args.source
            if not source.is_dir():
                raise CannotCheck(f"source directory {source} does not exist")
        else:
            temp = tempfile.TemporaryDirectory()
            source = Path(temp.name)
            copy_from_image(source)
        counted = count_source(source)
        if not counted:
            raise CannotCheck(f"no tests found in source {source}")
        entries = load_registry(root)
        violations = check_entries(entries, root) + check_against_source(entries, counted)
        if args.counts:
            print_counts(entries, counted)
        if violations:
            print("\n".join(violations), file=sys.stderr)
            return EXIT_VIOLATIONS
        print("check_upstream_tests: ok")
        return EXIT_OK
    except CannotCheck as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CANNOT_CHECK
    finally:
        if temp is not None:
            temp.cleanup()


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2],
                        help="repository root; default: the repository of this script")
    parser.add_argument("--source", type=Path,
                        help="upstream root; default: copied from the reference image")
    parser.add_argument("--counts", action="store_true", help="print the number of tests per kind")
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
