"""GATE-TESTREG-001: registry/inventory_upstream_tests.py and check_upstream_tests.py.

Every case runs on a small synthetic upstream tree and a temporary repository root; the real
registry and the real upstream sources are never touched.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECK = REPO / "tests" / "Gates" / "check_upstream_tests.py"
INVENTORY = REPO / "registry" / "inventory_upstream_tests.py"
SHA = "b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"
REGISTRY = "registry/upstream-tests.json"
EXCEPTIONS = "registry/exceptions.json"
REQUIRED = ("id", "upstream_test_id", "kind", "source", "csharp_counterpart", "platform",
            "tests", "status", "acceptance_criterion", "unfit_rationale")
ID_PATTERN = re.compile(r"^[A-Z][A-Z0-9]*-[A-Z][A-Z0-9]*-[0-9]{3}$")
VIOLATION = re.compile(r"^violation: ([a-z-]+): (\S+)(?: (\S+))?$")

EXPECTED_IDS = {
    "catboost/libs/foo/ut/foo_ut.cpp::FooSuite::First",
    "catboost/libs/foo/ut/foo_ut.cpp::FooSuite::Second",
    "library/cpp/bar/bar_ut.cpp::BarSuite::Case",
    "library/cpp/bar/bar_ut.cpp::Fixture::Other",
    "util/baz/baz_ut.cpp::BazSuite::One",
    "catboost/pytest/test.py::test_alpha",
    "catboost/pytest/test.py::TestX::test_beta",
    "catboost/jvm-packages/x/XTest.java::XTest::testOne",
}

TREE = {
    "catboost/libs/foo/ut/foo_ut.cpp": (
        "Y_UNIT_TEST_SUITE(FooSuite) {\n"
        "    Y_UNIT_TEST(First) {\n    }\n"
        "    // Y_UNIT_TEST(Commented) {}\n"
        "    Y_UNIT_TEST(Second) {\n    }\n"
        "}\n"),
    "library/cpp/bar/bar_ut.cpp": (
        "TEST(BarSuite, Case) {\n}\n"
        "TEST_F(Fixture, Other) {\n}\n"),
    "util/baz/baz_ut.cpp": (
        "Y_UNIT_TEST_SUITE(BazSuite) {\n    Y_UNIT_TEST(One) {\n    }\n}\n"),
    "catboost/pytest/test.py": (
        "def test_alpha():\n    pass\n\n\n"
        "class TestX:\n    def test_beta(self):\n        pass\n\n"
        "    def helper(self):\n        pass\n"),
    "catboost/jvm-packages/x/XTest.java": (
        "public class XTest {\n    @Test\n    public void testOne() {\n    }\n}\n"),
    "contrib/libs/x/x_ut.cpp": (
        "Y_UNIT_TEST_SUITE(Third) {\n    Y_UNIT_TEST(Party) {\n    }\n}\n"),
}


def run(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(script), *map(str, args)],
                          capture_output=True, text=True, check=False)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


class UpstreamTestsRegistryTestCase(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.source = base / "upstream"
        self.root = base / "root"
        for name, text in TREE.items():
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        (self.root / "registry").mkdir(parents=True)
        shutil.copy(REPO / EXCEPTIONS, self.root / EXCEPTIONS)
        self.registry_path = self.root / REGISTRY
        generated = run(INVENTORY, "--source", self.source, "--out", self.registry_path)
        self.assertEqual(generated.returncode, 0, generated.stderr)

    def check(self, *extra: str) -> subprocess.CompletedProcess:
        return run(CHECK, "--root", self.root, "--source", self.source, *extra)

    def registry(self) -> dict:
        return read(self.registry_path)

    def save(self, registry: dict) -> None:
        write(self.registry_path, registry)

    def entry(self, registry: dict, test_id: str) -> dict:
        return next(e for e in registry["entries"] if e["upstream_test_id"] == test_id)

    def violations(self, result: subprocess.CompletedProcess) -> list:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        lines = result.stderr.strip().splitlines()
        parsed = [VIOLATION.match(line) for line in lines]
        self.assertTrue(all(parsed), lines)
        return [m.groups() for m in parsed]

    def assert_error(self, result: subprocess.CompletedProcess, *words: str) -> None:
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertTrue(result.stderr.startswith("error: "), result.stderr)
        for word in words:
            self.assertIn(word, result.stderr)


class InventoryTests(UpstreamTestsRegistryTestCase):

    def test_registers_every_test_of_the_three_trees_and_no_contrib(self):
        ids = {e["upstream_test_id"] for e in self.registry()["entries"]}
        self.assertEqual(ids, EXPECTED_IDS)

    def test_registry_carries_schema_version_and_source_sha(self):
        registry = self.registry()
        self.assertEqual(registry["schema_version"], 1)
        self.assertEqual(registry["source_sha"], SHA)

    def test_every_entry_has_every_field_with_unported_defaults(self):
        for entry in self.registry()["entries"]:
            self.assertEqual(set(entry), set(REQUIRED), entry)
            self.assertRegex(entry["id"], ID_PATTERN)
            self.assertEqual(entry["source"]["sha"], SHA)
            self.assertEqual(entry["source"]["path"], entry["upstream_test_id"].split("::")[0])
            self.assertIsNone(entry["csharp_counterpart"])
            self.assertEqual(entry["tests"], [])
            self.assertEqual(entry["status"], "not-ported")
            self.assertIsNone(entry["unfit_rationale"])
            self.assertIsInstance(entry["platform"], str)
            self.assertTrue(entry["platform"])
            self.assertIsInstance(entry["acceptance_criterion"], str)
            self.assertTrue(entry["acceptance_criterion"])

    def test_ids_are_unique(self):
        ids = [e["id"] for e in self.registry()["entries"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_kinds_distinguish_cpp_pytest_and_jvm(self):
        kinds = {e["upstream_test_id"].split("::")[0]: e["kind"] for e in self.registry()["entries"]}
        self.assertEqual(len({kinds["catboost/libs/foo/ut/foo_ut.cpp"], kinds["catboost/pytest/test.py"],
                              kinds["catboost/jvm-packages/x/XTest.java"]}), 3)
        self.assertEqual(kinds["catboost/libs/foo/ut/foo_ut.cpp"], kinds["util/baz/baz_ut.cpp"])

    def test_generation_is_deterministic_and_ids_are_stable(self):
        again = self.root / "again.json"
        self.assertEqual(run(INVENTORY, "--source", self.source, "--out", again).returncode, 0)
        self.assertEqual(self.registry_path.read_bytes(), again.read_bytes())

    def test_missing_source_is_an_error(self):
        result = run(INVENTORY, "--source", self.source / "absent", "--out", self.root / "x.json")
        self.assert_error(result, "source")

    def test_source_without_tests_is_an_error(self):
        empty = self.source.parent / "empty"
        (empty / "catboost").mkdir(parents=True)
        result = run(INVENTORY, "--source", empty, "--out", self.root / "x.json")
        self.assert_error(result, "tests")


class CompletenessTests(UpstreamTestsRegistryTestCase):

    def test_complete_registry_passes(self):
        result = self.check()
        self.assertEqual((result.returncode, result.stdout.strip(), result.stderr),
                         (0, "check_upstream_tests: ok", ""))

    def test_check_writes_nothing_into_the_root(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.check()
        after = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_removed_entry_is_named(self):
        registry = self.registry()
        victim = "util/baz/baz_ut.cpp::BazSuite::One"
        registry["entries"].remove(self.entry(registry, victim))
        self.save(registry)
        self.assertEqual(self.violations(self.check()), [("missing-test", victim, None)])

    def test_every_removed_entry_is_reported(self):
        registry = self.registry()
        victims = ["catboost/pytest/test.py::test_alpha", "library/cpp/bar/bar_ut.cpp::BarSuite::Case"]
        for victim in victims:
            registry["entries"].remove(self.entry(registry, victim))
        self.save(registry)
        self.assertEqual(sorted(v[1] for v in self.violations(self.check())), sorted(victims))

    def test_removed_field_is_named_with_the_test(self):
        victim = "catboost/pytest/test.py::TestX::test_beta"
        pristine = self.registry_path.read_bytes()
        for field in REQUIRED:
            if field == "upstream_test_id":
                continue
            with self.subTest(field=field):
                self.registry_path.write_bytes(pristine)
                registry = self.registry()
                del self.entry(registry, victim)[field]
                self.save(registry)
                self.assertEqual(self.violations(self.check()), [("missing-field", victim, field)])

    def test_entry_without_a_test_id_is_not_a_pass(self):
        registry = self.registry()
        del registry["entries"][0]["upstream_test_id"]
        self.save(registry)
        self.assertNotEqual(self.check().returncode, 0)

    def test_entry_of_a_test_absent_from_the_source_is_stale(self):
        registry = self.registry()
        clone = dict(self.entry(registry, "util/baz/baz_ut.cpp::BazSuite::One"))
        clone["id"] = "UTIL-GHOST-001"
        clone["upstream_test_id"] = "util/baz/baz_ut.cpp::BazSuite::Ghost"
        registry["entries"].append(clone)
        self.save(registry)
        self.assertEqual(self.violations(self.check()),
                         [("stale-entry", "util/baz/baz_ut.cpp::BazSuite::Ghost", None)])

    def test_duplicate_id_is_reported(self):
        registry = self.registry()
        registry["entries"][1]["id"] = registry["entries"][0]["id"]
        self.save(registry)
        found = self.violations(self.check())
        self.assertEqual([v[0] for v in found], ["duplicate-id"])

    def test_unknown_status_is_reported(self):
        registry = self.registry()
        victim = "util/baz/baz_ut.cpp::BazSuite::One"
        self.entry(registry, victim)["status"] = "done-ish"
        self.save(registry)
        self.assertEqual(self.violations(self.check()), [("bad-status", victim, None)])

    def test_new_test_in_the_source_is_missing_from_the_registry(self):
        with (self.source / "util/baz/baz_ut.cpp").open("a", encoding="utf-8") as f:
            f.write("Y_UNIT_TEST_SUITE(Later) {\n    Y_UNIT_TEST(Added) {\n    }\n}\n")
        self.assertEqual(self.violations(self.check()),
                         [("missing-test", "util/baz/baz_ut.cpp::Later::Added", None)])

    def test_commented_out_test_is_not_required(self):
        ids = {e["upstream_test_id"] for e in self.registry()["entries"]}
        self.assertNotIn("catboost/libs/foo/ut/foo_ut.cpp::FooSuite::Commented", ids)
        self.assertEqual(self.check().returncode, 0)

    def test_contrib_tests_are_not_required(self):
        (self.source / "contrib/libs/x/y_ut.cpp").write_text(
            "Y_UNIT_TEST_SUITE(More) {\n    Y_UNIT_TEST(Other) {\n    }\n}\n", encoding="utf-8")
        self.assertEqual(self.check().returncode, 0)

    def test_count_is_taken_independently_of_the_registry(self):
        registry = self.registry()
        victim = self.entry(registry, "catboost/libs/foo/ut/foo_ut.cpp::FooSuite::Second")
        victim["upstream_test_id"] = "catboost/libs/foo/ut/foo_ut.cpp::FooSuite::Renamed"
        self.save(registry)
        found = {(v[0], v[1]) for v in self.violations(self.check())}
        self.assertEqual(found, {
            ("missing-test", "catboost/libs/foo/ut/foo_ut.cpp::FooSuite::Second"),
            ("stale-entry", "catboost/libs/foo/ut/foo_ut.cpp::FooSuite::Renamed")})


class UnfitTests(UpstreamTestsRegistryTestCase):
    VICTIM = "catboost/jvm-packages/x/XTest.java::XTest::testOne"

    def mark(self, status: str, rationale):
        registry = self.registry()
        entry = self.entry(registry, self.VICTIM)
        entry["status"] = status
        entry["unfit_rationale"] = rationale
        self.save(registry)
        return entry

    def approve(self, entry: dict, approval) -> None:
        exceptions = read(self.root / EXCEPTIONS)
        record = {"id": "EXC-900", "unit": entry["id"], "title": "Unfit test",
                  "description": "Infrastructure of a foreign language", "source": None,
                  "upstream_test_id": self.VICTIM, "date": "2026-12-02",
                  "criterion": "AD-20", "justification": "Self-test"}
        if approval:
            record["approval"] = approval
        exceptions["entries"].append(record)
        write(self.root / EXCEPTIONS, exceptions)

    def test_proposed_with_rationale_passes(self):
        self.mark("unfit-proposed", "Tests only a JVM build helper.")
        self.assertEqual(self.check().returncode, 0)

    def test_proposed_without_rationale_fails(self):
        self.mark("unfit-proposed", None)
        self.assertEqual(self.violations(self.check()), [("rationale-missing", self.VICTIM, None)])

    def test_proposed_with_blank_rationale_fails(self):
        self.mark("unfit-proposed", "   ")
        self.assertEqual(self.violations(self.check()), [("rationale-missing", self.VICTIM, None)])

    def test_unfit_without_an_approved_exception_fails(self):
        self.mark("unfit", "Tests only a JVM build helper.")
        self.assertEqual(self.violations(self.check()), [("unfit-not-approved", self.VICTIM, None)])

    def test_unfit_with_an_exception_lacking_approval_fails(self):
        entry = self.mark("unfit", "Tests only a JVM build helper.")
        self.approve(entry, None)
        self.assertEqual(self.violations(self.check()), [("unfit-not-approved", self.VICTIM, None)])

    def test_unfit_with_an_approved_exception_passes(self):
        entry = self.mark("unfit", "Tests only a JVM build helper.")
        self.approve(entry, {"by": "product owner", "date": "2026-12-02"})
        self.assertEqual(self.check().returncode, 0)

    def test_status_ported_requires_a_counterpart(self):
        registry = self.registry()
        entry = self.entry(registry, self.VICTIM)
        entry["status"] = "ported"
        self.save(registry)
        self.assertEqual(self.violations(self.check()), [("bad-status", self.VICTIM, None)])


class UnusableInputTests(UpstreamTestsRegistryTestCase):

    def test_missing_source_is_an_error(self):
        self.assert_error(run(CHECK, "--root", self.root, "--source", self.source / "absent"), "source")

    def test_source_without_tests_is_an_error(self):
        empty = self.source.parent / "empty"
        empty.mkdir()
        self.assert_error(run(CHECK, "--root", self.root, "--source", empty), "tests")

    def test_missing_registry_is_an_error(self):
        self.registry_path.unlink()
        self.assert_error(self.check(), "upstream-tests.json")

    def test_unreadable_registry_is_an_error(self):
        self.registry_path.write_text('{"schema_version": 1, "entries": [', encoding="utf-8")
        self.assert_error(self.check(), "upstream-tests.json")

    def test_empty_registry_is_not_a_pass(self):
        registry = self.registry()
        registry["entries"] = []
        self.save(registry)
        self.assertNotEqual(self.check().returncode, 0)

    def test_registry_of_another_sha_is_an_error(self):
        registry = self.registry()
        registry["source_sha"] = "0" * 40
        self.save(registry)
        self.assert_error(self.check(), "sha")


if __name__ == "__main__":
    unittest.main()
