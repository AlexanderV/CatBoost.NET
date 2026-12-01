"""Tests that the runner writes fixtures only for accepted, reproducible reference results.

A stand-in CLI replaces the reference binary: these tests check the runner, they
produce no expected values for the library.
"""

import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

import runner

REFERENCE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE_ID = "sha256:" + "1" * 64

# Two trees, two objects, two output components. FAKE_MODE selects a misbehaviour.
FAKE_CATBOOST = '''
import json, os, sys, uuid

mode = os.environ.get("FAKE_MODE", "")
arguments = sys.argv[1:]
option = lambda name: arguments[arguments.index(name) + 1]
SPLITS = [[{"border": 0.5}], [{"border": 1.5}, {"border": 2.5}]]
LEAVES = [[1, 3], [0, 2]]

if arguments[0] == "fit":
    if "--depth" in arguments and mode != "accept_depth":
        sys.stderr.write("AN EXCEPTION OCCURRED. Capture()+26 (0x%s)\\n??+0 (0x%s)\\n\\n"
                         "(TCatBoostException) options.cpp:128: Maximum tree depth is 16\\n"
                         % (uuid.uuid4().hex, uuid.uuid4().hex))
        sys.exit(1)
    if mode == "crash":
        os.kill(os.getpid(), 9)
    drift = 0.0
    if mode == "drift":
        with open(os.environ["FAKE_COUNTER"], "a+") as stream:
            stream.write("x")
            drift = stream.tell() * 1e-15
    model = {
        "model_info": {"model_guid": uuid.uuid4().hex, "train_finish_time": uuid.uuid4().hex,
                       "catboost_version_info": "v", "output_options": "o",
                       "params": {"random_seed": int(option("--random-seed"))}},
        "oblivious_trees": [
            {"splits": SPLITS[0], "leaf_weights": [1, 1],
             "leaf_values": [0.1, -0.1, 0.2 + drift, -0.2]},
            {"splits": SPLITS[1], "leaf_weights": [1, 1, 1, 1],
             "leaf_values": [0.01, -0.01, 0.02, -0.02, 0.03, -0.03, 0.04, -0.04]},
        ],
        "scale_and_bias": [2, [0.5, -0.5]],
    }
    os.makedirs("train")
    for name in ("model.bin", "model.json"):
        with open("train/" + name, "w") as stream:
            json.dump(model, stream)
    sys.exit(0)

if mode == "calc_error" and "--eval-period" not in arguments:
    sys.stderr.write("(TCatBoostException) calc.cpp:1: bad prediction type\\n")
    sys.exit(1)

with open(option("--model-file")) as stream:
    model = json.load(stream)
scale, bias = model["scale_and_bias"]
trees = [tree["leaf_values"] for tree in model["oblivious_trees"]]
leaf_calc = "--eval-period" in arguments
header = ["SampleId"]
if leaf_calc:
    header += ["RawFormulaVal:Class=%d:TreesCount=[%d,%d)" % (c, t, t + 1) for t in range(2) for c in range(2)]
else:
    header += ["RawFormulaVal:Class=0", "RawFormulaVal:Class=1"]
print_rows = ["\\t".join(header)]
for sample, leaves in enumerate(LEAVES):
    sums = [0.0, 0.0]
    row = [str(sample)]
    for tree, leaf in zip(trees, leaves):
        sums = [sums[c] + tree[leaf * 2 + c] for c in range(2)]
        cumulative = [scale * sums[c] + bias[c] for c in range(2)]
        if mode == "fractional_leaves" and leaf_calc:
            cumulative = [value + 0.5 for value in cumulative]
        if leaf_calc:
            row += ["%.10g" % value for value in cumulative]
    if not leaf_calc:
        error = 1e-8 if mode == "wrong_predictions" else 0.0
        row += ["%.10g" % (value + error) for value in cumulative]
    print_rows.append("\\t".join(row))
with open(option("--output-path"), "w") as stream:
    stream.write("\\n".join(print_rows) + "\\n")
'''

ENVIRONMENT = {
    "catboost": {"tag": "v1.2.10", "sha": "a" * 40, "binary_reported_commit": "a" * 40, "binary_sha256": "b" * 64},
    "platform": {"os": "os", "arch": "x86_64", "libc": "libc"},
    "compiler": {"clang": "clang"},
    "simd": "simd",
    "base_image": "base",
    "backends": ["cpu"],
}


def read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def tree(directory):
    """Every file under a directory with its content."""
    return {os.path.relpath(os.path.join(folder, file), directory): read(os.path.join(folder, file))
            for folder, _, files in os.walk(directory) for file in files}


class RunnerTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        self.data = self.path("data")
        self.target = self.path("tests", "TestData")
        self.catboost = self.path("catboost")
        write(self.catboost, f"#!{sys.executable}\n{textwrap.dedent(FAKE_CATBOOST)}")
        os.chmod(self.catboost, 0o755)
        write(self.path("environment.json"), json.dumps(ENVIRONMENT))
        write(self.path("reference.lock"), json.dumps(
            {"image": {"image_id": IMAGE_ID}, "description": {"catboost": ENVIRONMENT["catboost"]}}))
        files = {}
        for role in ("learn", "test", "column_description"):
            write(os.path.join(self.data, role), role + "\n")
            files[role] = {"path": role, "sha256": hashlib.sha256(f"{role}\n".encode()).hexdigest()}
        self.description = {
            "dataset": {"name": "fake", "files": files},
            "operation": "fit",
            "parameters": {"fit": {"loss_function": "MultiClass", "iterations": 2},
                           "prediction_types": ["RawFormulaVal"]},
            "seed": 7,
            "backend": "cpu",
            "threads": 3,
            "expected": {"outcome": "success"},
            "comparison_policy": "ad22",
        }
        self.runs = 0
        self.errors = ""

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def case(self, name="case", description=None):
        path = self.path("cases", f"{name}.json")
        write(path, json.dumps(self.description if description is None else description))
        return path

    def error_case(self, name="case"):
        self.description["parameters"]["fit"]["depth"] = 17
        self.description["expected"]["outcome"] = "error"
        return self.case(name)

    def main(self, *arguments):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(io.StringIO()):
            status = runner.main(list(arguments))
        self.errors = errors.getvalue()
        return status

    def run_once(self, paths, image_id=IMAGE_ID):
        self.runs += 1
        output = self.path(f"run{self.runs}")
        os.makedirs(output)
        status = self.main("run", "--data", self.data, "--catboost", self.catboost,
                           "--environment", self.path("environment.json"), "--image-id", image_id,
                           "--output", output, *paths)
        return status, output

    def publish(self, first, second):
        return self.main("publish", "--first", first, "--second", second, "--target", self.target,
                         "--lock", self.path("reference.lock"))

    def fixtures(self, *paths, image_id=IMAGE_ID):
        """The whole pipeline, as run.sh drives it; returns the exit code."""
        outputs = []
        for _ in range(2):
            status, output = self.run_once(paths or [self.case()], image_id)
            if status:
                return status
            outputs.append(output)
        return self.publish(*outputs)

    def assert_nothing_written(self, status, expected_status, *fragments):
        self.assertEqual(expected_status, status, self.errors)
        for fragment in fragments:
            self.assertIn(fragment, self.errors)
        self.assertFalse(os.path.exists(self.target))


class SuccessTests(RunnerTestCase):
    def test_writes_fixtures_with_leaves_predictions_and_manifest(self):
        status = self.fixtures()

        self.assertEqual(0, status, self.errors)
        case = os.path.join(self.target, "case")
        self.assertEqual(["leaf_indexes.tsv", "manifest.json", "model.json", "predictions.tsv"],
                         sorted(os.listdir(case)))
        self.assertEqual("SampleId\tTree=0\tTree=1\n0\t1\t3\n1\t0\t2\n",
                         read(os.path.join(case, "leaf_indexes.tsv")))
        model = json.loads(read(os.path.join(case, "model.json")))
        self.assertEqual({"params": {"random_seed": 7}}, model["model_info"])
        manifest = json.loads(read(os.path.join(case, "manifest.json")))
        self.assertEqual(ENVIRONMENT["catboost"]["sha"], manifest["reference"]["sha"])
        self.assertEqual(IMAGE_ID, manifest["reference"]["image_id"])
        self.assertEqual(self.description["parameters"], manifest["parameters"])
        self.assertEqual((7, 3, "cpu"), (manifest["seed"], manifest["threads"], manifest["backend"]))
        self.assertEqual(self.description["dataset"]["files"], manifest["inputs"])
        self.assertEqual(list(runner.compare.EXCLUDED_MODEL_FIELDS), manifest["excluded_model_fields"])
        self.assertEqual(["calc", "calc_leaves", "fit"], sorted(manifest["commands"]))
        self.assertEqual(["--random-seed", "7", "-T", "3", "--task-type", "CPU"],
                         manifest["commands"]["fit"][10:16])
        for command in manifest["commands"].values():
            self.assertEqual("3", command[command.index("-T") + 1])
        for file, digest in manifest["outputs"].items():
            self.assertEqual(hashlib.sha256(read(os.path.join(case, file)).encode()).hexdigest(), digest)
        self.assertEqual(3, len(manifest["outputs"]))

    def test_second_generation_leaves_the_fixtures_untouched(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        before = tree(self.target)
        inode = os.stat(os.path.join(self.target, "case")).st_ino

        status = self.fixtures()

        self.assertEqual(0, status, self.errors)
        self.assertEqual(before, tree(self.target))
        self.assertEqual(inode, os.stat(os.path.join(self.target, "case")).st_ino)
        self.assertEqual(["TestData"], os.listdir(self.path("tests")))

    def test_reference_predictions_that_the_leaves_do_not_reproduce_fail(self):
        with mock.patch.dict(os.environ, FAKE_MODE="wrong_predictions"):
            status = self.fixtures()

        self.assert_nothing_written(status, 1, "case", "reconstruction mismatch", "object 0")

    def test_leaf_sums_that_are_not_leaf_numbers_fail(self):
        with mock.patch.dict(os.environ, FAKE_MODE="fractional_leaves"):
            status = self.fixtures()

        self.assert_nothing_written(status, 1, "do not give one of 2 leaf numbers")

    def test_failed_command_of_a_success_case_fails(self):
        with mock.patch.dict(os.environ, FAKE_MODE="calc_error"):
            status = self.fixtures()

        self.assert_nothing_written(status, 1, "calc failed with exit code 1", "bad prediction type")


class ExpectedErrorTests(RunnerTestCase):
    def test_records_the_exit_code_and_the_message_without_the_backtrace(self):
        status = self.fixtures(self.error_case())

        self.assertEqual(0, status, self.errors)
        case = os.path.join(self.target, "case")
        self.assertEqual(["error.json", "manifest.json"], sorted(os.listdir(case)))
        self.assertEqual({"step": "fit", "exit_code": 1,
                          "message": "(TCatBoostException) options.cpp:128: Maximum tree depth is 16"},
                         json.loads(read(os.path.join(case, "error.json"))))
        self.assertEqual(["fit"], list(json.loads(read(os.path.join(case, "manifest.json")))["commands"]))

    def test_records_an_error_of_calc(self):
        self.description["expected"]["outcome"] = "error"

        with mock.patch.dict(os.environ, FAKE_MODE="calc_error"):
            status = self.fixtures()

        self.assertEqual(0, status, self.errors)
        error = json.loads(read(os.path.join(self.target, "case", "error.json")))
        self.assertEqual(("calc", 1), (error["step"], error["exit_code"]))

    def test_success_instead_of_the_error_fails(self):
        with mock.patch.dict(os.environ, FAKE_MODE="accept_depth"):
            status = self.fixtures(self.error_case())

        self.assert_nothing_written(status, 1, "expected an error, the reference succeeded")

    def test_a_crash_is_not_an_expected_error(self):
        self.description["expected"]["outcome"] = "error"

        with mock.patch.dict(os.environ, FAKE_MODE="crash"):
            status = self.fixtures()

        self.assert_nothing_written(status, 1, "killed by signal 9")


class InvalidDescriptionTests(RunnerTestCase):
    def assert_rejected(self, description, *fragments):
        status = self.fixtures(self.case(description=description))

        self.assert_nothing_written(status, 2, "case.json", *fragments)

    def test_each_missing_required_field_is_named(self):
        for field in ("dataset", "operation", "parameters", "seed", "backend", "threads", "expected",
                      "comparison_policy"):
            with self.subTest(field=field):
                description = copy.deepcopy(self.description)
                del description[field]

                self.assert_rejected(description, f"missing required field '{field}'")

    def test_unknown_operation_is_named(self):
        self.description["operation"] = "x"

        self.assert_rejected(self.description, "unknown operation 'x'")

    def test_unknown_field_such_as_a_tolerance_is_rejected(self):
        self.description["tolerance"] = 0.1

        self.assert_rejected(self.description, "unknown field 'tolerance'")

    def test_parameters_that_belong_to_other_fields_are_rejected(self):
        for key in ("random_seed", "seed", "thread_count", "threads", "task_type", "backend"):
            with self.subTest(key=key):
                description = copy.deepcopy(self.description)
                description["parameters"]["fit"][key] = 1

                self.assert_rejected(description, f"parameter '{key}' is set only by the description fields")

    def test_parameters_that_name_files_are_rejected(self):
        for key in ("params_file", "learn_pairs", "test_set", "train_dir", "init_model", "cd"):
            with self.subTest(key=key):
                description = copy.deepcopy(self.description)
                description["parameters"]["fit"][key] = "x"

                self.assert_rejected(description, f"parameter '{key}' names a file")

    def test_a_field_given_twice_is_rejected(self):
        path = self.case()
        write(path, read(path).replace('"seed": 7', '"seed": 7, "seed": 8'))

        status = self.fixtures(path)

        self.assert_nothing_written(status, 2, "duplicate field(s) seed")

    def test_one_invalid_description_stops_all_of_them_before_any_run(self):
        valid = self.case("good")
        broken = self.case("other", {})

        status, output = self.run_once([valid, broken])

        self.assertEqual(2, status)
        self.assertIn("other.json", self.errors)
        self.assertEqual([], os.listdir(output))


class InputTests(RunnerTestCase):
    def test_changed_input_is_reported_and_existing_fixtures_stay(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        before = tree(self.target)
        expected = self.description["dataset"]["files"]["test"]["sha256"]
        write(os.path.join(self.data, "test"), "changed\n")

        status = self.fixtures()

        self.assertEqual(2, status)
        self.assertIn(f"input mismatch: test: expected {expected}, "
                      f"actual {hashlib.sha256(b'changed' + bytes([10])).hexdigest()}", self.errors)
        self.assertEqual(before, tree(self.target))

    def test_missing_input_is_reported(self):
        os.remove(os.path.join(self.data, "learn"))

        status = self.fixtures()

        self.assert_nothing_written(status, 2, "input mismatch: learn", "actual <missing>")


class ReproducibilityTests(RunnerTestCase):
    def test_runs_that_differ_in_the_last_digit_fail_with_file_and_difference(self):
        with mock.patch.dict(os.environ, FAKE_MODE="drift", FAKE_COUNTER=self.path("counter")):
            status = self.fixtures()

        self.assert_nothing_written(status, 1, "not reproducible: case/model.json: line ")

    def test_one_differing_case_keeps_every_fixture(self):
        paths = [self.case("first"), self.case("second")]
        self.assertEqual(0, self.fixtures(*paths), self.errors)
        before = tree(self.target)
        self.description["seed"] = 8
        paths = [self.case("first"), self.case("second")]
        _, first = self.run_once(paths)
        _, second = self.run_once(paths)
        write(os.path.join(second, "second", "predictions.tsv"), "other\n")

        status = self.publish(first, second)

        self.assertEqual(1, status)
        self.assertIn("second/predictions.tsv: line 1", self.errors)
        self.assertEqual(before, tree(self.target))

    def test_failed_replacement_restores_the_previous_fixtures(self):
        paths = [self.case("first"), self.case("second")]
        self.assertEqual(0, self.fixtures(*paths), self.errors)
        before = tree(self.target)
        self.description["seed"] = 8
        paths = [self.case("first"), self.case("second")]
        rename = os.rename

        def fail_on_second(source, destination):
            if destination == os.path.join(self.target, "second") and f"{os.sep}new{os.sep}" in source:
                raise OSError("disk")
            rename(source, destination)

        with mock.patch.object(runner.os, "rename", side_effect=fail_on_second):
            status = self.fixtures(*paths)

        self.assertEqual(2, status)
        self.assertEqual(before, tree(self.target))
        self.assertEqual(["TestData"], os.listdir(self.path("tests")))


class ImageTests(RunnerTestCase):
    def test_publish_refuses_results_of_another_image(self):
        other = "sha256:" + "2" * 64

        status = self.fixtures(image_id=other)

        self.assert_nothing_written(status, 2, f"expected {IMAGE_ID}", f"actual {other}")

    def check(self, **environment):
        write(self.path("environment.json"), json.dumps({**ENVIRONMENT, **environment}))
        paths = [self.case()]
        _, first = self.run_once(paths, "sha256:" + "2" * 64)
        _, second = self.run_once(paths, "sha256:" + "2" * 64)
        before = tree(self.target)
        status = self.main("check", "--first", first, "--second", second, "--committed", self.target)
        self.assertEqual(before, tree(self.target))
        return status

    def test_check_accepts_another_build_with_the_same_results(self):
        self.assertEqual(0, self.fixtures(), self.errors)

        status = self.check(catboost={**ENVIRONMENT["catboost"], "binary_sha256": "c" * 64})

        self.assertEqual(0, status, self.errors)

    def test_check_reports_a_difference_from_the_committed_fixtures(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        self.description["seed"] = 8

        status = self.check()

        self.assertEqual(1, status)
        self.assertIn("differs from the committed fixtures: case/model.json", self.errors)

    def test_run_sh_does_not_start_with_an_image_other_than_the_locked_one(self):
        other = "sha256:" + "2" * 64
        log = self.path("docker.log")
        docker = self.path("bin", "docker")
        write(docker, f'#!/bin/sh\necho "$@" >> "{log}"\necho "{other}"\n')
        os.chmod(docker, 0o755)
        locked = json.loads(read(os.path.join(REFERENCE, "reference.lock")))["image"]["image_id"]
        environment = {**os.environ, "PATH": f"{os.path.dirname(docker)}{os.pathsep}{os.environ['PATH']}",
                       "CATBOOST_REFERENCE_CACHE": self.path("cache")}

        result = subprocess.run([shutil.which("bash"), os.path.join(REFERENCE, "run.sh")], env=environment,
                                capture_output=True, text=True)

        self.assertEqual(2, result.returncode)
        self.assertIn(f"expected {locked}", result.stderr)
        self.assertIn(f"actual {other}", result.stderr)
        self.assertEqual(["image inspect --format {{.Id}} catboost-reference:v1.2.10"], read(log).splitlines())


class CommittedDescriptionTests(unittest.TestCase):
    def test_every_committed_description_is_valid_and_has_fixtures(self):
        cases = os.path.join(REFERENCE, "cases")

        fixtures = os.path.join(os.path.dirname(REFERENCE), "tests", "TestData")

        names = sorted(os.listdir(cases))

        self.assertEqual(sorted(f"{case}.json" for case in os.listdir(fixtures)), names)
        for name in names:
            with self.subTest(name=name):
                runner.validate_description(json.loads(read(os.path.join(cases, name))))


if __name__ == "__main__":
    unittest.main()
