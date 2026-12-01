"""ARCH-LAYERS-001: `dotnet test` rejects a dependency against the layer direction."""

import os
import unittest
import xml.etree.ElementTree as ElementTree

import gate_harness as harness

REFERENCES_TEST = "ProjectReferences_OfSourceProjects_FollowTheLayerDirection"
PROJECTS_TEST = "SourceProjects_OnDisk_AreExactlyTheModulesOfTheDiagram"


class LayerDirectionGateTests(harness.GateTestCase):
    """One copy of the repository per class; every case reverts its change."""

    @classmethod
    def setUpClass(cls):
        directory = harness.temporary_directory(cls.addClassCleanup)
        cls.root = harness.copy_repository(directory / "repo")
        cls.results = directory / "results"

    def run_tests(self, name: str):
        """Returns the dotnet result and the failed tests with their messages."""
        results = self.results / name
        result = harness.dotnet(
            self.root, "test", "CatBoost.sln", "--logger", "trx;LogFileName=tests.trx",
            "--results-directory", str(results))
        report = results / "tests.trx"
        self.assertTrue(report.is_file(), harness.output_of(result)[-6000:])
        failed = {
            test.attrib["testName"]: "".join(test.itertext())
            for test in ElementTree.parse(report).findall(".//{*}UnitTestResult")
            if test.attrib["outcome"] != "Passed"
        }
        return result, failed

    def assert_reference_rejected(self, name: str, project: str, target: str):
        """`target` is the path of the referenced project from the repository root."""
        source = harness.source_project(project)
        include = os.path.relpath(target, os.path.dirname(source)).replace(os.sep, "/")
        item = f'<ItemGroup><ProjectReference Include="{include}" /></ItemGroup>'
        with harness.injected(self.root, project_xml={source: item}):
            result, failed = self.run_tests(name)

        self.assert_exit(1, result)
        self.assertEqual([REFERENCES_TEST], sorted(failed))
        referenced = target.rsplit("/", 1)[1].removesuffix(".csproj")
        self.assertIn(f"{project} must not reference {referenced}", failed[REFERENCES_TEST])
        self.assertEqual(1, failed[REFERENCES_TEST].count(" must not reference "))

    def test_unmodified_copy_passes(self):
        result, failed = self.run_tests("unmodified")

        self.assert_exit(0, result)
        self.assertEqual({}, failed)

    def test_reference_to_a_sibling_layer_fails(self):
        self.assert_reference_rejected(
            "sibling", "CatBoost.Features", harness.source_project("CatBoost.Metrics"))

    def test_reference_to_an_unreachable_engine_fails(self):
        self.assert_reference_rejected(
            "engine", "CatBoost.Analysis", harness.source_project("CatBoost.Training.Cpu"))

    def test_reference_from_src_to_a_benchmark_project_fails(self):
        self.assert_reference_rejected(
            "outside", "CatBoost.Core", harness.OTHER_PROJECTS[2])

    def test_project_outside_the_diagram_fails(self):
        extra = "src/CatBoost.Extra/CatBoost.Extra.csproj"
        with harness.injected(self.root, files={extra: '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n'}):
            result, failed = self.run_tests("extra")

        self.assert_exit(1, result)
        self.assertEqual([PROJECTS_TEST], sorted(failed))
        self.assertIn("CatBoost.Extra", failed[PROJECTS_TEST])


if __name__ == "__main__":
    unittest.main()
