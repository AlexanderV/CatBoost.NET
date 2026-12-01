"""GATE-BUILD-001 and GATE-FORBIDDEN-001: `dotnet build` rejects deliberate violations."""

import json
import shutil
import unittest

import gate_harness as harness

CORE = harness.source_project("CatBoost.Core")


def csharp(namespace: str, members: str, usings: str = "", modifiers: str = "static") -> str:
    """A type that builds cleanly apart from what the members do."""
    return (
        f"{usings}namespace {namespace};\n\n"
        "/// <summary>Gate self-test.</summary>\n"
        f"public {modifiers} class GateProbe\n{{\n{members}}}\n"
    )


def method(signature: str, *body: str) -> str:
    lines = "".join(f"        {line}\n" for line in body)
    return f"    /// <summary>Gate self-test.</summary>\n    public static {signature}\n    {{\n{lines}    }}\n"


CLEAN = method("int Twice(int value)", "return value + value;")
NULLABLE = method("int Measure(string? text)", "return text.Length;")
EMPTY_BLOCK = method(
    "int Twice(int value)", "if (value > 0)", "{", "}", "", "return value + value;")
IDENTICAL_METHODS = "\n".join(
    method(f"int {name}(int value)", "int doubled = value + value;", "return doubled * value;")
    for name in ("Left", "Right"))
RANDOM_INSTANCE = method("int Draw(int seed)", "return new System.Random(seed).Next();")
RANDOM_MEMBER = method("int Draw(System.Random source)", "return source.Next();")
RANDOM_SHARED = method("int Draw()", "return System.Random.Shared.Next();")
NATIVE_LIBRARY = method(
    "nint Open(string path)", "return System.Runtime.InteropServices.NativeLibrary.Load(path);")
# Internal declarations: a public one or a trivial private wrapper is also a SonarAnalyzer finding.
DLL_IMPORT = (
    '    [DllImport("native", EntryPoint = "abs")]\n'
    "    internal static extern int NativeAbs(int value);\n"
)
LIBRARY_IMPORT = (
    '    [LibraryImport("native", EntryPoint = "abs")]\n'
    "    internal static partial int NativeAbs(int value);\n"
)
TRIM_UNSAFE = method("System.Type? Find(string name)", "return System.Type.GetType(name);")
AOT_UNSAFE = method(
    "System.Array ValuesOf(System.Type type)", "return System.Enum.GetValues(type);")
INTEROP = "using System.Runtime.InteropServices;\n\n"


class BuildGateTestCase(harness.GateTestCase):
    """One copy of the repository per class, built once without violations."""

    @classmethod
    def setUpClass(cls):
        directory = harness.temporary_directory(cls.addClassCleanup)
        cls.root = harness.copy_repository(directory / "repo")
        cls.baseline = harness.dotnet(cls.root, "build", "CatBoost.sln")

    def setUp(self):
        self.assert_exit(0, self.baseline)

    def build(self, project: str, *, files=None, project_xml=None, alone=False):
        arguments = ["build", project]
        if alone:
            arguments += ["--no-restore", "--no-dependencies"]
        with harness.injected(self.root, files, project_xml):
            return harness.dotnet(self.root, *arguments)

    def build_source(self, source: str, project: str = CORE, **options):
        directory = project.rsplit("/", 1)[0]
        return self.build(project, files={f"{directory}/GateProbe.cs": source}, **options)

    def assert_rejected(self, result, code: str, *mentions: str, companion: str = ""):
        """The build fails with this error code and no other diagnostic.

        `companion` is a second rule that may report the very same construct.
        """
        self.assert_exit(1, result)
        output = harness.output_of(result)
        self.assertEqual(
            {("error", code)}, harness.diagnostics(output) - {("error", companion)}, output[-6000:])
        reported = [line for line in output.splitlines() if f"error {code}" in line]
        for mention in mentions:
            self.assertTrue(
                any(mention in line for line in reported),
                f"no {code} line mentions {mention}: {reported}")

    def assert_clean(self, result):
        self.assert_exit(0, result)
        self.assertEqual(set(), harness.diagnostics(harness.output_of(result)))


class AnalyzerGateTests(BuildGateTestCase):
    """GATE-BUILD-001: every warning, nullable, code style and SonarAnalyzer rules."""

    def test_type_without_violation_builds(self):
        self.assert_clean(self.build_source(csharp("CatBoost.Core", CLEAN)))

    def test_compiler_warning_fails_the_build(self):
        source = csharp("CatBoost.Core", CLEAN, usings="#warning Gate self-test.\n")

        self.assert_rejected(self.build_source(source), "CS1030")

    def test_nullable_violation_fails_the_build(self):
        self.assert_rejected(self.build_source(csharp("CatBoost.Core", NULLABLE)), "CS8602")

    def test_block_scoped_namespace_fails_the_build(self):
        source = (
            "namespace CatBoost.Core\n{\n"
            "    /// <summary>Gate self-test.</summary>\n"
            "    public static class GateProbe\n    {\n"
            "        /// <summary>Gate self-test.</summary>\n"
            "        public static int Twice(int value)\n        {\n"
            "            return value + value;\n        }\n    }\n}\n"
        )

        self.assert_rejected(self.build_source(source), "IDE0161")

    def test_empty_nested_block_fails_the_build(self):
        self.assert_rejected(self.build_source(csharp("CatBoost.Core", EMPTY_BLOCK)), "S108")

    def test_identical_methods_fail_the_build(self):
        self.assert_rejected(
            self.build_source(csharp("CatBoost.Core", IDENTICAL_METHODS)), "S4144")

    def test_rules_apply_to_test_and_benchmark_projects(self):
        cases = {"CS8602": NULLABLE, "S108": EMPTY_BLOCK}
        for project in harness.OTHER_PROJECTS:
            namespace = project.split("/")[1]
            for code, members in cases.items():
                with self.subTest(project=project, code=code):
                    result = self.build_source(
                        csharp(namespace, members), project, alone=True)

                    self.assert_rejected(result, code)

    def test_every_project_has_the_strict_build_properties(self):
        names = ("TargetFramework", "Nullable", "TreatWarningsAsErrors", "Deterministic",
                 "EnforceCodeStyleInBuild", "RestorePackagesWithLockFile", "IsAotCompatible")
        sources = [harness.source_project(name) for name in harness.SOURCE_PROJECTS]
        for project in [*sources, *harness.OTHER_PROJECTS]:
            with self.subTest(project=project):
                result = harness.run(
                    [harness.dotnet_executable(), "msbuild", project,
                     f"-getProperty:{','.join(names)}"],
                    self.root)
                self.assert_exit(0, result)
                actual = json.loads(result.stdout)["Properties"]
                aot = actual.pop("IsAotCompatible")

                self.assertEqual(
                    {"TargetFramework": "net10.0", "Nullable": "enable",
                     "TreatWarningsAsErrors": "true", "Deterministic": "true",
                     "EnforceCodeStyleInBuild": "true", "RestorePackagesWithLockFile": "true"},
                    actual)
                if project in sources and not project.endswith("CatBoost.ML.csproj"):
                    self.assertEqual("true", aot.lower())


class BannedApiGateTests(BuildGateTestCase):
    """GATE-FORBIDDEN-001: System.Random and P/Invoke under src/."""

    def test_system_random_instance_fails_the_build(self):
        result = self.build_source(csharp("CatBoost.Core", RANDOM_INSTANCE))

        # S2245 is SonarAnalyzer's pseudorandom hotspot on the same constructor call.
        self.assert_rejected(result, "RS0030", "Random", companion="S2245")

    def test_system_random_shared_fails_the_build(self):
        result = self.build_source(csharp("CatBoost.Core", RANDOM_SHARED))

        self.assert_rejected(result, "RS0030", "Random")

    def test_system_random_is_banned_in_every_source_project(self):
        for name in harness.SOURCE_PROJECTS:
            with self.subTest(project=name):
                result = self.build_source(
                    csharp(name, RANDOM_MEMBER), harness.source_project(name), alone=True)

                self.assert_rejected(result, "RS0030", "Random")

    def test_dll_import_fails_the_build(self):
        result = self.build_source(csharp("CatBoost.Core", DLL_IMPORT, usings=INTEROP))

        self.assert_rejected(result, "RS0030", "DllImport")

    def test_library_import_fails_the_build(self):
        source = csharp("CatBoost.Core", LIBRARY_IMPORT, usings=INTEROP, modifiers="static partial")
        # The source generator needs unsafe code; without it the build would fail for another reason.
        unsafe = "<PropertyGroup><AllowUnsafeBlocks>true</AllowUnsafeBlocks></PropertyGroup>"

        result = self.build(
            CORE, files={"src/CatBoost.Core/GateProbe.cs": source}, project_xml={CORE: unsafe})

        self.assert_rejected(result, "RS0030", "LibraryImport")

    def test_native_library_fails_the_build(self):
        result = self.build_source(csharp("CatBoost.Core", NATIVE_LIBRARY))

        self.assert_rejected(result, "RS0030", "NativeLibrary")

    def test_system_random_is_allowed_outside_src(self):
        result = self.build_source(
            csharp("CatBoost.Benchmarks", RANDOM_MEMBER), harness.OTHER_PROJECTS[2])

        self.assert_clean(result)


class ReferenceDirectoryGateTests(BuildGateTestCase):
    """GATE-FORBIDDEN-001: no project under src/ takes anything from reference/."""

    PROBE = "reference/gate-probe"

    def items(self, item: str) -> str:
        return f"<ItemGroup>{item}</ItemGroup>"

    def probe_assembly(self) -> bytes:
        built = self.root / "src/CatBoost.Metrics/bin/Debug/net10.0/CatBoost.Metrics.dll"
        return built.read_bytes()

    def assert_reference_rejected(self, item: str, files: dict, assemblies: tuple = ()):
        probe = self.root / self.PROBE
        probe.mkdir(parents=True)
        try:
            for name in assemblies:
                (probe / name).write_bytes(self.probe_assembly())

            result = self.build(CORE, files=files, project_xml={CORE: self.items(item)})

            self.assert_rejected(result, "CBN0001", "reference/")
        finally:
            # The probe project also leaves its bin/, obj/ and lock file behind.
            shutil.rmtree(probe)

    def test_project_reference_to_reference_fails_the_build(self):
        self.assert_reference_rejected(
            '<ProjectReference Include="../../reference/gate-probe/Probe.csproj" />',
            {f"{self.PROBE}/Probe.csproj": '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n'})

    def test_assembly_hint_path_into_reference_fails_the_build(self):
        self.assert_reference_rejected(
            '<Reference Include="CatBoost.Metrics">'
            "<HintPath>../../reference/gate-probe/CatBoost.Metrics.dll</HintPath></Reference>",
            {}, ("CatBoost.Metrics.dll",))

    def test_compile_item_from_reference_fails_the_build(self):
        self.assert_reference_rejected(
            '<Compile Include="../../reference/gate-probe/GateProbe.cs" />',
            {f"{self.PROBE}/GateProbe.cs": csharp("CatBoost.Core", CLEAN)})

    def test_data_items_from_reference_fail_the_build(self):
        for kind in ("EmbeddedResource", "Content", "None"):
            with self.subTest(item=kind):
                self.assert_reference_rejected(
                    f'<{kind} Include="../../reference/gate-probe/probe.txt" />',
                    {f"{self.PROBE}/probe.txt": "probe\n"})

    def test_analyzer_from_reference_fails_the_build(self):
        self.assert_reference_rejected(
            '<Analyzer Include="../../reference/gate-probe/Probe.dll" />', {}, ("Probe.dll",))

    def test_additional_file_from_reference_fails_the_build(self):
        self.assert_reference_rejected(
            '<AdditionalFiles Include="../../reference/gate-probe/probe.txt" />',
            {f"{self.PROBE}/probe.txt": "probe\n"})

    def test_indirect_path_into_reference_fails_the_build(self):
        self.assert_reference_rejected(
            '<None Include="$(MSBuildThisFileDirectory)../../src/../reference/gate-probe/probe.txt" />',
            {f"{self.PROBE}/probe.txt": "probe\n"})

    def test_directory_named_reference_inside_a_project_builds(self):
        result = self.build(
            CORE, files={"src/CatBoost.Core/reference/GateProbe.cs": csharp("CatBoost.Core", CLEAN)})

        self.assert_clean(result)

    def test_project_outside_src_may_use_reference(self):
        project = harness.OTHER_PROJECTS[1]
        item = self.items('<None Include="../../reference/reference.lock" />')

        self.assert_clean(self.build(project, project_xml={project: item}))


class TrimGateTests(BuildGateTestCase):
    """GATE-FORBIDDEN-001: trim and AOT unsafe calls under src/, except CatBoost.ML (AD-11)."""

    def test_trim_unsafe_call_fails_every_core_source_project(self):
        for name in harness.SOURCE_PROJECTS:
            if name == "CatBoost.ML":
                continue
            with self.subTest(project=name):
                result = self.build_source(
                    csharp(name, TRIM_UNSAFE), harness.source_project(name), alone=True)

                self.assert_rejected(result, "IL2057")

    def test_aot_unsafe_call_fails_the_build(self):
        self.assert_rejected(self.build_source(csharp("CatBoost.Core", AOT_UNSAFE)), "IL3050")

    def test_integration_project_may_use_reflection(self):
        result = self.build_source(
            csharp("CatBoost.ML", TRIM_UNSAFE), harness.source_project("CatBoost.ML"))

        self.assert_clean(result)


if __name__ == "__main__":
    unittest.main()
