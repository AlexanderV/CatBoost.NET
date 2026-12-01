"""GATE-DUPLICATE-001: check_duplicates.py, contract in tests/Gates/README.md.

Fixtures keep a wide margin from the threshold of 50 tokens and 5 lines.
"""

import os
import re
import shutil
import sys
import unittest

import gate_harness as harness

SCRIPT = harness.GATES / "check_duplicates.py"

_CLONE = re.compile(r"^duplicate: (\S+):(\d+)-(\d+) (\S+):(\d+)-(\d+)$")

# Two unrelated bodies, each far above the threshold (about 100 tokens).
SUMS = """total += left * 3 - right;
total ^= right << 2;
total += (left & right) | 7;
total -= left / (right + 11);
total += total % 13;
total *= left > right ? 5 : 9;
total += (right - left) * (right + left);
total |= left >> 1;
total += left * right + 17;""".split("\n")
PRODUCTS = """int product = value * value + 101;
while (product > scale)
{
    product -= scale + 103;
}

for (int index = 0; index < scale; index++)
{
    product += index ^ 107;
}

product = product < 0 ? -product : product % 109;""".split("\n")
RENAMED = """sum += first * 203 - second;
sum ^= second << 202;
sum += (first & second) | 207;
sum -= first / (second + 211);
sum += sum % 213;
sum *= first > second ? 205 : 209;
sum += (second - first) * (second + first);
sum |= first >> 201;
sum += first * second + 217;""".split("\n")


def method(name: str, parameters: str, first: str, body: list, result: str) -> str:
    lines = "".join(f"        {line}".rstrip() + "\n" for line in body)
    return (
        f"    /// <summary>{name}.</summary>\n"
        f"    public static int {name}({parameters})\n    {{\n"
        f"        {first}\n{lines}        return {result};\n    }}\n"
    )


def sums(name: str) -> str:
    return method(name, "int left, int right", "int total = left + right;", SUMS, "total")


def products(name: str) -> str:
    return method(name, "int value, int scale", "scale = scale + 1;", PRODUCTS, "product")


def static_class(namespace: str, name: str, *members: str) -> str:
    return (
        f"namespace {namespace};\n\n/// <summary>{name}.</summary>\n"
        f"public static class {name}\n{{\n" + "\n".join(members) + "}\n"
    )


FIRST = "src/CatBoost.Core/GateFirst.cs"
SECOND = "src/CatBoost.Data/GateSecond.cs"
FIRST_SOURCE = static_class("CatBoost.Core", "GateFirst", sums("Alpha"))
SECOND_SOURCE = static_class("CatBoost.Data", "GateSecond", sums("Beta"))
# The clone starts on the parameter list (line 7) and ends on the closing brace of the class.
SUMS_RANGE = (7, 21)

GENERICS = """namespace CatBoost.Core;

/// <summary>One generic method with several instantiations.</summary>
public static class GateGenerics
{
    /// <summary>Largest value.</summary>
    public static T Largest<T>(T[] values)
        where T : System.IComparable<T>
    {
        T best = values[0];
        for (int index = 1; index < values.Length; index++)
        {
            if (values[index].CompareTo(best) > 0)
            {
                best = values[index];
            }
        }

        return best;
    }

    /// <summary>Instantiation for int.</summary>
    public static int OfInt32(int[] values)
    {
        return Largest<int>(values);
    }

    /// <summary>Instantiation for long.</summary>
    public static long OfInt64(long[] values)
    {
        return Largest<long>(values);
    }

    /// <summary>Instantiation for double.</summary>
    public static double OfDouble(double[] values)
    {
        return Largest<double>(values);
    }
}
"""


class DuplicateGateTestCase(harness.GateTestCase):

    def setUp(self):
        self.root = self.make_repository()

    def check(self, root=None):
        return harness.python(SCRIPT, "--root", root or self.root)

    def assert_passes(self, result):
        self.assert_exit(0, result)
        self.assertEqual("check_duplicates: ok", result.stdout.strip())
        self.assertEqual("", result.stderr.strip())

    def assert_clones(self, result, *expected):
        """Each expected clone is a pair of (path, start, end); the order inside a pair is free."""
        self.assert_exit(1, result)
        actual = []
        for line in result.stderr.splitlines():
            match = _CLONE.match(line)
            self.assertIsNotNone(match, f"unexpected stderr line: {line}")
            actual.append(sorted([(match[1], int(match[2]), int(match[3])),
                                  (match[4], int(match[5]), int(match[6]))]))
        self.assertEqual(sorted(sorted(clone) for clone in expected), sorted(actual))
        self.assertNotIn("check_duplicates: ok", result.stdout)

    def assert_cannot_check(self, result, missing: str):
        self.assert_exit(2, result)
        self.assertTrue(
            any(line.startswith("error: ") and missing in line for line in result.stderr.splitlines()),
            result.stderr)
        self.assertNotIn("duplicate: ", result.stderr)
        self.assertNotIn("check_duplicates: ok", result.stdout)


class UnmodifiedRepositoryTests(DuplicateGateTestCase):

    def test_unmodified_copy_passes(self):
        self.assert_passes(self.check())

    def test_default_root_is_the_repository_of_the_script(self):
        self.assert_passes(harness.python(SCRIPT))


class CloneTests(DuplicateGateTestCase):

    def test_block_in_two_files_fails_with_both_places(self):
        harness.write(self.root, FIRST, FIRST_SOURCE)
        harness.write(self.root, SECOND, SECOND_SOURCE)

        self.assert_clones(self.check(), ((FIRST, *SUMS_RANGE), (SECOND, *SUMS_RANGE)))

    def test_block_repeated_in_one_file_fails_with_both_places(self):
        harness.write(
            self.root, FIRST,
            static_class("CatBoost.Core", "GateFirst", sums("Alpha"), sums("Beta")))

        self.assert_clones(self.check(), ((FIRST, 7, 20), (FIRST, 23, 36)))

    def test_every_clone_is_reported(self):
        third = "src/CatBoost.Core/GateThird.cs"
        fourth = "src/CatBoost.Data/GateFourth.cs"
        harness.write(self.root, FIRST, FIRST_SOURCE)
        harness.write(self.root, SECOND, SECOND_SOURCE)
        harness.write(self.root, third, static_class("CatBoost.Core", "GateThird", products("Gamma")))
        harness.write(self.root, fourth, static_class("CatBoost.Data", "GateFourth", products("Delta")))

        self.assert_clones(
            self.check(),
            ((FIRST, *SUMS_RANGE), (SECOND, *SUMS_RANGE)),
            ((third, 7, 24), (fourth, 7, 24)))

    def test_directory_ignored_by_git_is_still_checked(self):
        first = "src/CatBoost.Core/Release/GateFirst.cs"
        harness.write(self.root, first, FIRST_SOURCE)
        harness.write(self.root, SECOND, SECOND_SOURCE)
        harness.write(self.root, "src/.gitignore", "GateSecond.cs\n")

        self.assert_clones(self.check(), ((first, *SUMS_RANGE), (SECOND, *SUMS_RANGE)))

    def test_bin_and_obj_are_not_checked(self):
        harness.write(self.root, FIRST, FIRST_SOURCE)
        harness.write(self.root, "src/CatBoost.Data/obj/GateSecond.cs", SECOND_SOURCE)
        harness.write(self.root, "src/CatBoost.Data/bin/GateSecond.cs", SECOND_SOURCE)

        self.assert_passes(self.check())

    def test_code_outside_src_is_not_checked(self):
        harness.write(self.root, "tests/CatBoost.Tests/GateFirst.cs", FIRST_SOURCE)
        harness.write(self.root, "tests/CatBoost.Tests/GateSecond.cs", SECOND_SOURCE)

        self.assert_passes(self.check())

    def test_renamed_copy_is_not_searched(self):
        harness.write(self.root, FIRST, FIRST_SOURCE)
        harness.write(
            self.root, SECOND,
            static_class(
                "CatBoost.Data", "GateSecond",
                method("Beta", "int first, int second", "int sum = first + second;", RENAMED, "sum")))

        self.assert_passes(self.check())

    def test_short_block_is_below_the_token_threshold(self):
        for path, namespace, name in ((FIRST, "CatBoost.Core", "GateFirst"),
                                      (SECOND, "CatBoost.Data", "GateSecond")):
            harness.write(
                self.root, path,
                f"namespace {namespace};\n\npublic static class {name}\n{{\n"
                f"    public static int {name}Sum(int left, int right)\n    {{\n"
                "        return left + right;\n    }\n}\n")

        self.assert_passes(self.check())

    def test_long_block_of_few_tokens_is_below_the_token_threshold(self):
        # 14 identical lines, about 26 tokens.
        members = "One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve".split()
        body = "".join(f"    {member},\n" for member in members)
        harness.write(self.root, FIRST, f"namespace CatBoost.Core;\n\npublic enum GateFirst\n{{\n{body}}}\n")
        harness.write(self.root, SECOND, f"namespace CatBoost.Data;\n\npublic enum GateSecond\n{{\n{body}}}\n")

        self.assert_passes(self.check())

    def test_dense_block_of_two_lines_is_below_the_line_threshold(self):
        # About 100 identical tokens on 2 lines.
        expression = " + ".join(f"left * {i} - right % {i + 1}" for i in range(2, 14))
        for path, namespace, name in ((FIRST, "CatBoost.Core", "GateFirst"),
                                      (SECOND, "CatBoost.Data", "GateSecond")):
            harness.write(
                self.root, path,
                f"namespace {namespace};\n\npublic static class {name}\n{{\n"
                f"    public static int {name}Sum(int left, int right) {{ return {expression}; }}\n}}\n")

        self.assert_passes(self.check())

    def test_generic_method_with_several_instantiations_passes(self):
        harness.write(self.root, "src/CatBoost.Core/GateGenerics.cs", GENERICS)

        self.assert_passes(self.check())

    def test_check_writes_nothing_into_the_root(self):
        harness.write(self.root, FIRST, FIRST_SOURCE)
        harness.write(self.root, SECOND, SECOND_SOURCE)
        before = harness.snapshot(self.root)

        result = self.check()

        self.assert_exit(1, result)
        self.assertEqual(before, harness.snapshot(self.root))


def wrapped_in_ignore_markers(source: str) -> str:
    """Surrounds the only method of a class with the ignore comments of jscpd (lines 6 and 22)."""
    head, brace, tail = source.partition("{\n")
    return f"{head}{brace}// jscpd:ignore-start\n{tail.removesuffix('}' + chr(10))}// jscpd:ignore-end\n}}\n"


def with_comment_on_each_statement(source: str, word: str) -> str:
    """Appends a comment of its own to every statement; the line numbers stay."""
    return "".join(
        f"{line} // {word} note {number}\n" if line.endswith(";") else f"{line}\n"
        for number, line in enumerate(source.splitlines(), 1))


HEADER = "".join(
    f"// Shared header line {number}: copyright notice and license terms repeated in every file.\n"
    for number in range(1, 16))


class ContractCloneTests(DuplicateGateTestCase):

    def test_ignore_markers_of_the_tool_do_not_hide_a_copy(self):
        harness.write(self.root, FIRST, wrapped_in_ignore_markers(FIRST_SOURCE))
        harness.write(self.root, SECOND, wrapped_in_ignore_markers(SECOND_SOURCE))

        # The markers add one line above the signature and one above the closing brace of the class.
        self.assert_clones(self.check(), ((FIRST, 8, 23), (SECOND, 8, 23)))

    def test_differing_comments_do_not_hide_a_copy(self):
        harness.write(self.root, FIRST, with_comment_on_each_statement(FIRST_SOURCE, "first"))
        harness.write(self.root, SECOND, with_comment_on_each_statement(SECOND_SOURCE, "second"))

        self.assert_clones(self.check(), ((FIRST, *SUMS_RANGE), (SECOND, *SUMS_RANGE)))

    def test_shared_comment_header_is_not_a_clone(self):
        harness.write(self.root, FIRST, HEADER + FIRST_SOURCE)
        harness.write(
            self.root, SECOND,
            HEADER + static_class("CatBoost.Data", "GateSecond", products("Gamma")))

        self.assert_passes(self.check())

    def test_clone_in_a_file_larger_than_one_megabyte_is_found(self):
        padding = "".join(
            f"// Padding line {number:05} makes this file larger than one megabyte.\n"
            for number in range(20000))
        harness.write(self.root, FIRST, FIRST_SOURCE + padding)
        harness.write(self.root, SECOND, SECOND_SOURCE)
        self.assertGreater((self.root / FIRST).stat().st_size, 1024 * 1024)

        self.assert_clones(self.check(), ((FIRST, *SUMS_RANGE), (SECOND, *SUMS_RANGE)))


class ToolConfigurationTests(DuplicateGateTestCase):
    """A .jscpd.json of the checked repository has no effect, wherever the check is started."""

    HIDING = (
        '{"ignore": ["**/*.cs"], "minTokens": 100000, "minLines": 100000, "maxSize": "1b",'
        ' "threshold": 100, "exitCode": 0}\n'
    )
    TIGHTENING = '{"minTokens": 1, "minLines": 1, "threshold": 0, "exitCode": 1}\n'

    def check_from_the_root(self, config: str):
        for folder in ("", "src/", "tests/Gates/"):
            harness.write(self.root, f"{folder}.jscpd.json", config)
        return harness.run([sys.executable, "-B", SCRIPT, "--root", self.root], self.root)

    def test_configuration_cannot_hide_a_copy(self):
        harness.write(self.root, FIRST, FIRST_SOURCE)
        harness.write(self.root, SECOND, SECOND_SOURCE)

        result = self.check_from_the_root(self.HIDING)

        self.assert_clones(result, ((FIRST, *SUMS_RANGE), (SECOND, *SUMS_RANGE)))

    def test_configuration_cannot_tighten_the_threshold(self):
        # Under minTokens 1 these two short methods would be a clone.
        for path, namespace, name in ((FIRST, "CatBoost.Core", "GateFirst"),
                                      (SECOND, "CatBoost.Data", "GateSecond")):
            harness.write(
                self.root, path,
                f"namespace {namespace};\n\npublic static class {name}\n{{\n"
                f"    public static int {name}Sum(int left, int right)\n    {{\n"
                "        return left + right;\n    }\n}\n")

        self.assert_passes(self.check_from_the_root(self.TIGHTENING))


class MissingDataTests(DuplicateGateTestCase):

    def copied_script(self):
        gates = self.make_directory() / "tests" / "Gates"
        shutil.copytree(
            harness.GATES, gates, ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
        return gates / "check_duplicates.py"

    def test_missing_src_fails(self):
        shutil.rmtree(self.root / "src")

        self.assert_cannot_check(self.check(), "src")

    def test_src_without_sources_fails(self):
        for source in (self.root / "src").rglob("*.cs"):
            source.unlink()
        harness.write(self.root, "src/CatBoost.Core/obj/Generated.cs", FIRST_SOURCE)

        self.assert_cannot_check(self.check(), "src")

    def test_missing_tool_fails(self):
        script = self.copied_script()

        self.assert_cannot_check(harness.python(script, "--root", self.root), "jscpd")

    def test_tool_from_the_path_is_not_used(self):
        script = self.copied_script()
        fake = harness.write(self.make_directory(), "jscpd", "#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        path = f"{fake.parent}{os.pathsep}{os.environ['PATH']}"

        result = harness.python(script, "--root", self.root, env={"PATH": path})

        self.assert_cannot_check(result, "jscpd")

    def test_tool_from_the_checked_root_is_not_used(self):
        script = self.copied_script()
        installed = harness.GATES / "node_modules"
        self.assertTrue(installed.is_dir(), "run `npm ci --prefix tests/Gates` first")
        shutil.copytree(installed, self.root / "tests" / "Gates" / "node_modules", symlinks=True)

        self.assert_cannot_check(harness.python(script, "--root", self.root), "jscpd")

    def test_failing_tool_fails_the_check(self):
        script = self.copied_script()
        installed = harness.GATES / "node_modules"
        self.assertTrue(installed.is_dir(), "run `npm ci --prefix tests/Gates` first")
        modules = script.parent / "node_modules"
        shutil.copytree(installed, modules, symlinks=True)
        # Every way of starting jscpd now exits with an error: the launcher and the native binaries.
        for launcher in modules.glob("jscpd/*.js"):
            launcher.write_text("#!/usr/bin/env node\nprocess.exit(70);\n", encoding="utf-8")
        binaries = [path for path in modules.glob("jscpd-*/bin/*") if path.is_file()]
        self.assertTrue(binaries)
        for binary in binaries:
            binary.write_text("#!/bin/sh\nexit 70\n", encoding="utf-8")
            binary.chmod(0o755)

        self.assert_cannot_check(harness.python(script, "--root", self.root), "jscpd")


if __name__ == "__main__":
    unittest.main()
