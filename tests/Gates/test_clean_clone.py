"""GATE-CLEAN-001: a clean copy of the unmodified repository builds and tests without warnings."""

import json
import unittest
import xml.etree.ElementTree as ElementTree

import gate_harness as harness

# Versions of the spine, section "Stack".
STACK = {
    "NUnit": "5.0.0",
    "NUnit3TestAdapter": "6.3.1",
    "Microsoft.NET.Test.Sdk": "18.12.0",
    "FsCheck.NUnit": "3.6.0",
    "Verify.NUnit": "33.8.0",
    "TngTech.ArchUnitNET.NUnit": "0.13.5",
    "BenchmarkDotNet": "0.15.8",
    "SonarAnalyzer.CSharp": "10.37.0.15768",
    "Microsoft.CodeAnalysis.BannedApiAnalyzers": "5.6.0",
    "AwesomeAssertions": "9.6.0",
}


def project_files(root):
    return sorted(
        path for folder in ("src", "tests", "benchmarks") for path in (root / folder).rglob("*.csproj"))


class CleanCloneTests(harness.GateTestCase):

    def test_clean_copy_builds_and_tests_without_warnings(self):
        root = self.make_repository()
        results = self.make_directory()
        locks = {path: (root / path).read_bytes()
                 for path in (p.parent / "packages.lock.json" for p in project_files(root))}

        build = harness.dotnet(root, "build", "CatBoost.sln")
        test = harness.dotnet(
            root, "test", "CatBoost.sln", "--logger", "trx;LogFileName=tests.trx",
            "--results-directory", str(results))

        self.assert_exit(0, build)
        self.assertRegex(build.stdout, r"(?m)^\s*0 Warning\(s\)")
        self.assertRegex(build.stdout, r"(?m)^\s*0 Error\(s\)")
        self.assert_exit(0, test)
        self.assertEqual(set(), harness.diagnostics(harness.output_of(test)))
        counters = ElementTree.parse(results / "tests.trx").find(".//{*}Counters").attrib
        self.assertGreater(int(counters["total"]), 0)
        self.assertEqual(counters["total"], counters["executed"])
        self.assertEqual(counters["total"], counters["passed"])
        for path, content in locks.items():
            self.assertEqual(content, path.read_bytes(), f"restore rewrote {path}")

    def test_sdk_is_pinned_without_roll_forward(self):
        settings = json.loads((harness.REPO / "global.json").read_text(encoding="utf-8-sig"))

        self.assertEqual({"version": "10.0.404", "rollForward": "disable"}, settings["sdk"])
        version = harness.run([harness.dotnet_executable(), "--version"], harness.REPO)
        self.assertEqual("10.0.404", version.stdout.strip())

    def test_package_versions_are_central_and_follow_the_stack(self):
        central = ElementTree.parse(harness.REPO / "Directory.Packages.props")
        versions = {item.attrib["Include"]: item.attrib["Version"]
                    for item in central.iter("PackageVersion")}

        self.assertEqual(STACK, {name: versions.get(name) for name in STACK})
        for path in [*project_files(harness.REPO), harness.REPO / "Directory.Build.props"]:
            for item in ElementTree.parse(path).iter("PackageReference"):
                self.assertNotIn("Version", item.attrib, f"{path}: {item.attrib}")
                self.assertNotIn("VersionOverride", item.attrib, f"{path}: {item.attrib}")

    def test_every_project_has_a_lock_file(self):
        projects = project_files(harness.REPO)

        expected = {*map(harness.source_project, harness.SOURCE_PROJECTS), *harness.OTHER_PROJECTS}
        self.assertLessEqual(expected, {path.relative_to(harness.REPO).as_posix() for path in projects})
        for path in projects:
            self.assertTrue((path.parent / "packages.lock.json").is_file(), path)


if __name__ == "__main__":
    unittest.main()
