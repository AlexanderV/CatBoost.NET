"""GATE-LICENSE-001: check_licenses.py, contract in tests/Gates/README.md.

The check runs on a restored copy of the repository, with a copy of the nuspec files as the NuGet
packages folder, so that both the registry and the package metadata can be changed.
"""

import json
import os
import re
import shutil
import unittest
from pathlib import Path

import gate_harness as harness

SCRIPT = harness.GATES / "check_licenses.py"
ALLOWED = ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause")
REGISTRY = "registry/licenses.json"
NPM_LOCK = "tests/Gates/package-lock.json"
CORE = harness.source_project("CatBoost.Core")
SONAR = ("nuget", "SonarAnalyzer.CSharp", "10.37.0.15768")
NUNIT = ("nuget", "NUnit", "5.0.0")
CECIL = ("nuget", "Mono.Cecil", "0.11.6")
ASSERTIONS = ("nuget", "AwesomeAssertions", "9.6.0")
JSCPD = ("npm", "jscpd", "5.4.3")
SDK = ("dotnet-sdk", "dotnet-sdk", "10.0.404")

_VIOLATION = re.compile(
    r"^violation: (\S+) (\S+) (\S+) \((shipped|tool)\): ([a-z-]+): \S.*$")


def approval(scope: str) -> dict:
    return {"by": "product owner", "date": "2026-12-01", "scope": scope, "reason": "Self-test"}


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def installed_packages() -> Path:
    return Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget" / "packages")


class LicenseGateTestCase(harness.GateTestCase):

    def setUp(self):
        self.root = self.make_repository()
        self.restore()
        self.packages = self.make_directory() / "packages"
        for nuspec in installed_packages().glob("*/*/*.nuspec"):
            target = self.packages / nuspec.relative_to(installed_packages())
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(nuspec, target)

    def restore(self):
        self.assert_exit(0, harness.dotnet(self.root, "restore", "CatBoost.sln"))

    def check(self):
        return harness.python(SCRIPT, "--root", self.root, "--packages", self.packages)

    def assert_passes(self, result=None):
        result = result or self.check()
        self.assert_exit(0, result)
        self.assertEqual("check_licenses: ok", result.stdout.strip())
        self.assertEqual("", result.stderr.strip())

    def assert_violations(self, *expected):
        """Exactly these (ecosystem, name, version, use, code) violations and nothing else."""
        result = self.check()
        self.assert_exit(1, result)
        actual = []
        for line in result.stderr.splitlines():
            match = _VIOLATION.match(line)
            self.assertIsNotNone(match, f"unexpected stderr line: {line}")
            actual.append(match.groups())
        self.assertEqual(sorted(expected), sorted(actual))
        self.assertNotIn("check_licenses: ok", result.stdout)

    def assert_cannot_check(self, missing: str):
        result = self.check()
        self.assert_exit(2, result)
        self.assertTrue(
            any(line.startswith("error: ") and missing in line for line in result.stderr.splitlines()),
            result.stderr)
        self.assertNotIn("violation: ", result.stderr)
        self.assertNotIn("check_licenses: ok", result.stdout)

    # Registry and metadata edits. Every test first proves that the unmodified copy passes.

    def records(self, key) -> list:
        ecosystem, name, version = key
        return [
            record for record in read_json(self.root / REGISTRY)["packages"]
            if (record["ecosystem"], record["name"].lower(), record["version"])
            == (ecosystem, name.lower(), version)
        ]

    def edit_record(self, key, **changes):
        """Changes the record of a package; `remove=True` drops it."""
        ecosystem, name, version = key
        path = self.root / REGISTRY
        registry = read_json(path)
        index = next(
            i for i, record in enumerate(registry["packages"])
            if (record["ecosystem"], record["name"].lower(), record["version"])
            == (ecosystem, name.lower(), version))
        if changes.pop("remove", False):
            del registry["packages"][index]
        else:
            registry["packages"][index].update(changes)
        write_json(path, registry)

    def add_record(self, key, license_id: str, **extra):
        ecosystem, name, version = key
        path = self.root / REGISTRY
        registry = read_json(path)
        registry["packages"].append({
            "ecosystem": ecosystem, "name": name, "version": version,
            "license": license_id, "evidence": "self-test", **extra})
        write_json(path, registry)

    def set_license(self, key, license_id: str, **changes):
        """Gives a package this license in its metadata and its record alike."""
        ecosystem, name, version = key
        if ecosystem == "nuget":
            identifier = name.lower()
            nuspec = self.packages / identifier / version / f"{identifier}.nuspec"
            text, count = re.subn(
                r'(<license type="expression">)[^<]*(</license>)',
                rf"\g<1>{license_id}\g<2>", nuspec.read_text(encoding="utf-8-sig"))
            self.assertEqual(1, count, f"{nuspec} has no license expression")
            nuspec.write_text(text, encoding="utf-8")
        elif ecosystem == "npm":
            path = self.root / NPM_LOCK
            lock = read_json(path)
            lock["packages"][f"node_modules/{name}"]["license"] = license_id
            write_json(path, lock)
        self.edit_record(key, license=license_id, **changes)

    def reference_from_core(self, xml: str):
        harness.add_to_project(self.root, CORE, f"<ItemGroup>{xml}</ItemGroup>")
        self.restore()


class UnmodifiedRepositoryTests(LicenseGateTestCase):

    def test_unmodified_copy_passes(self):
        self.assert_passes()

    def test_default_root_and_packages_folder_pass(self):
        script = self.root / "tests" / "Gates" / "check_licenses.py"

        self.assert_passes(harness.python(script))

    def test_check_writes_nothing_into_the_root(self):
        before = harness.snapshot(self.root)

        self.assert_passes()
        self.assertEqual(before, harness.snapshot(self.root))


class MissingRecordTests(LicenseGateTestCase):

    def assert_missing_record_fails(self, key, use="tool"):
        self.assert_passes()
        self.edit_record(key, remove=True)

        self.assert_violations((*key, use, "no-record"))

    def test_direct_package_without_record_fails(self):
        self.assert_missing_record_fails(NUNIT)

    def test_transitive_package_without_record_fails(self):
        self.assert_missing_record_fails(CECIL)

    def test_npm_package_of_another_platform_without_record_fails(self):
        self.assert_missing_record_fails(("npm", "jscpd-darwin-arm64", "5.4.3"))

    def test_sdk_without_record_fails(self):
        self.assert_missing_record_fails(SDK)

    def test_record_of_another_version_does_not_count(self):
        self.assert_passes()
        self.edit_record(NUNIT, version="4.3.2")

        self.assert_violations((*NUNIT, "tool", "no-record"))

    def test_nuget_names_are_compared_without_case(self):
        self.assert_passes()
        self.edit_record(NUNIT, name="nunit")

        self.assert_passes()

    def test_local_tool_needs_a_record(self):
        self.assert_passes()
        harness.write(
            self.root, ".config/dotnet-tools.json",
            json.dumps({"version": 1, "isRoot": True, "tools": {
                "dotnet-stryker": {"version": "5.2.0", "commands": ["dotnet-stryker"]}}}))
        harness.write(
            self.packages, "dotnet-stryker/5.2.0/dotnet-stryker.nuspec",
            '<?xml version="1.0"?>\n<package><metadata><id>dotnet-stryker</id><version>5.2.0</version>'
            '<license type="expression">Apache-2.0</license></metadata></package>\n')

        self.assert_violations(("nuget", "dotnet-stryker", "5.2.0", "tool", "no-record"))
        self.add_record(("nuget", "dotnet-stryker", "5.2.0"), "Apache-2.0")
        self.assert_passes()

    def test_every_violation_is_reported(self):
        self.assert_passes()
        self.edit_record(NUNIT, remove=True)
        self.edit_record(JSCPD, remove=True)

        self.assert_violations((*NUNIT, "tool", "no-record"), (*JSCPD, "tool", "no-record"))

    def test_unused_record_is_allowed(self):
        self.assert_passes()
        self.add_record(("nuget", "Unused.Package", "1.0.0"), "GPL-3.0-only")

        self.assert_passes()


class AllowedLicenseTests(LicenseGateTestCase):

    def test_each_allowed_license_passes_without_approval(self):
        self.assert_passes()
        for license_id in ALLOWED:
            with self.subTest(license=license_id):
                self.set_license(NUNIT, license_id, approval=None)

                self.assert_passes()

    def test_nuget_license_outside_the_list_fails(self):
        self.assert_passes()
        self.set_license(NUNIT, "GPL-3.0-only", approval=None)

        self.assert_violations((*NUNIT, "tool", "license-not-allowed"))

    def test_npm_license_outside_the_list_fails(self):
        self.assert_passes()
        self.set_license(JSCPD, "GPL-3.0-only", approval=None)

        self.assert_violations((*JSCPD, "tool", "license-not-allowed"))

    def test_sdk_license_outside_the_list_fails(self):
        self.assert_passes()
        self.edit_record(SDK, license="LicenseRef-SelfTest", approval=None)

        self.assert_violations((*SDK, "tool", "license-not-allowed"))

    def test_compound_expression_needs_approval(self):
        self.assert_passes()
        self.set_license(NUNIT, "MIT OR Apache-2.0", approval=None)

        self.assert_violations((*NUNIT, "tool", "license-not-allowed"))

    def test_approval_of_either_scope_covers_a_tool(self):
        self.assert_passes()
        for scope in ("tool", "shipped"):
            with self.subTest(scope=scope):
                self.set_license(NUNIT, "GPL-3.0-only", approval=approval(scope))

                self.assert_passes()


class ShippedLicenseTests(LicenseGateTestCase):

    def assert_shipped_needs_shipped_approval(self, key):
        self.set_license(key, "GPL-3.0-only", approval=None)
        self.assert_violations((*key, "shipped", "license-not-allowed"))
        self.edit_record(key, approval=approval("tool"))
        self.assert_violations((*key, "shipped", "license-not-allowed"))
        self.edit_record(key, approval=approval("shipped"))
        self.assert_passes()

    def test_direct_dependency_of_a_source_project_is_shipped(self):
        self.assert_passes()
        self.reference_from_core('<PackageReference Include="AwesomeAssertions" />')
        self.assert_passes()

        self.assert_shipped_needs_shipped_approval(ASSERTIONS)

    def test_private_package_with_runtime_assets_is_shipped(self):
        self.assert_passes()
        self.reference_from_core('<PackageReference Include="AwesomeAssertions" PrivateAssets="all" />')

        self.assert_shipped_needs_shipped_approval(ASSERTIONS)

    def test_transitive_dependency_of_a_source_project_is_shipped(self):
        self.assert_passes()
        self.reference_from_core('<PackageReference Include="TngTech.ArchUnitNET.NUnit" />')

        self.assert_shipped_needs_shipped_approval(CECIL)


class SonarAnalyzerTests(LicenseGateTestCase):

    def test_sonar_passes_as_an_approved_tool(self):
        self.assert_passes()

        records = self.records(SONAR)

        self.assertEqual(1, len(records))
        self.assertNotIn(records[0]["license"], ALLOWED)
        self.assertEqual("tool", records[0]["approval"]["scope"])

    def test_sonar_without_approval_fails_like_any_package(self):
        self.assert_passes()
        self.edit_record(SONAR, approval=None)

        self.assert_violations((*SONAR, "tool", "license-not-allowed"))

    def test_sonar_in_what_ships_fails(self):
        self.assert_passes()
        self.reference_from_core(
            '<PackageReference Remove="SonarAnalyzer.CSharp" />'
            '<PackageReference Include="SonarAnalyzer.CSharp" />')

        self.assert_violations((*SONAR, "shipped", "license-not-allowed"))


class MetadataTests(LicenseGateTestCase):

    def test_record_that_differs_from_the_nuspec_fails(self):
        self.assert_passes()
        self.edit_record(NUNIT, license="Apache-2.0")

        self.assert_violations((*NUNIT, "tool", "license-mismatch"))

    def test_record_that_differs_from_the_npm_lock_fails(self):
        self.assert_passes()
        self.edit_record(JSCPD, license="Apache-2.0")

        self.assert_violations((*JSCPD, "tool", "license-mismatch"))

    def test_license_given_as_a_file_is_not_compared(self):
        self.assert_passes()
        self.edit_record(SONAR, license="LicenseRef-SelfTest")

        self.assert_passes()


class MissingDataTests(LicenseGateTestCase):

    def assert_without_file_fails(self, relative: str, named: str):
        self.assert_passes()
        (self.root / relative).unlink()

        self.assert_cannot_check(named)

    def test_missing_source_projects_fail(self):
        self.assert_passes()
        shutil.rmtree(self.root / "src")

        self.assert_cannot_check("src")

    def test_missing_lock_file_of_a_source_project_fails(self):
        self.assert_without_file_fails(
            "src/CatBoost.Core/packages.lock.json", "packages.lock.json")

    def test_missing_lock_file_of_a_test_project_fails(self):
        self.assert_without_file_fails(
            "tests/CatBoost.Tests/packages.lock.json", "packages.lock.json")

    def test_project_that_was_not_restored_fails(self):
        self.assert_without_file_fails(
            "src/CatBoost.Core/obj/project.assets.json", "project.assets.json")

    def test_package_absent_from_the_packages_folder_fails(self):
        self.assert_passes()
        shutil.rmtree(self.packages / "nunit")

        self.assert_cannot_check("nuspec")

    def test_missing_npm_lock_fails(self):
        self.assert_without_file_fails(NPM_LOCK, "package-lock.json")

    def test_missing_global_json_fails(self):
        self.assert_without_file_fails("global.json", "global.json")

    def test_missing_registry_fails(self):
        self.assert_without_file_fails(REGISTRY, "licenses.json")

    def test_unreadable_json_fails(self):
        self.assert_passes()
        for relative, named in ((REGISTRY, "licenses.json"),
                                ("src/CatBoost.Core/packages.lock.json", "packages.lock.json"),
                                (NPM_LOCK, "package-lock.json"),
                                ("global.json", "global.json")):
            with self.subTest(file=relative):
                path = self.root / relative
                content = path.read_bytes()
                path.write_text("{", encoding="utf-8")

                self.assert_cannot_check(named)
                path.write_bytes(content)

    def test_malformed_registry_fails(self):
        self.assert_passes()
        path = self.root / REGISTRY
        content = path.read_bytes()
        nunit = self.records(NUNIT)[0]
        incomplete = {key: value for key, value in approval("tool").items() if key != "reason"}
        cases = {
            "duplicate key": [nunit, dict(nunit, name="nunit")],
            "missing evidence": [{k: v for k, v in nunit.items() if k != "evidence"}],
            "incomplete approval": [dict(nunit, approval=incomplete)],
            "unknown scope": [dict(nunit, approval=approval("everything"))],
            "unknown ecosystem": [dict(nunit, ecosystem="pip")],
        }
        for case, replacement in cases.items():
            with self.subTest(case=case):
                registry = json.loads(content)
                registry["packages"] = [
                    r for r in registry["packages"] if r["name"].lower() != "nunit"] + replacement
                write_json(path, registry)

                self.assert_cannot_check("licenses.json")


if __name__ == "__main__":
    unittest.main()
