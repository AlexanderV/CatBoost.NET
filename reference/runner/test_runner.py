"""Tests that the runner writes fixtures only for accepted, reproducible reference results.

A stand-in CLI replaces the reference and the instrumented binary: these tests
check the runner, they produce no expected values for the library.
"""

import contextlib
import copy
import gzip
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
INSTRUMENTED_ID = "sha256:" + "3" * 64
INSTRUMENTED = {"instrumented_image_id": INSTRUMENTED_ID, "instrumented_binary_sha256": "b" * 64,
                "instrumented_patch_sha256": "d" * 64}

# Two trees, two objects, two output components. FAKE_MODE selects a misbehaviour.
# With the dump variables it also stands in for the instrumented binary: a dump of
# as many iterations as --iterations asks for, each with one split choice.
FAKE_CATBOOST = '''
import json, os, sys, uuid

mode = os.environ.get("FAKE_MODE", "")
arguments = sys.argv[1:]
option = lambda name: arguments[arguments.index(name) + 1]
SPLITS = [[{"border": 0.5}], [{"border": 1.5}, {"border": 2.5}]]
LEAVES = [[1, 3], [0, 2]]
DUMP = os.environ.get("CATBOOST_REFERENCE_DUMP")
STATE = os.environ.get("CATBOOST_REFERENCE_DUMP_STATE")


def records(iteration, differs):
    split = {"type": "float", "feature": 0, "bin": iteration, "border": 0.5}
    unmarked = mode == "dump_unmarked" and iteration == 2
    candidate = {"features": [{"type": "float", "feature": 0, "bins": [[iteration, iteration, 0.5, 1.0, 1.5]]}],
                 "best": {"bin": iteration, "split": split}, "chosen": not unmarked}
    return [{"record": "split", "iteration": iteration, "depth": 0, "candidates": [candidate], "chosen": split,
             "removed": None},
            {"record": "iteration", "iteration": iteration, "rng": {"call_count": iteration}, "approx": {},
             "tree": {"splits": [split]}, "leaf_values": [[0.25 if differs else 0.5]]}]


def dump():
    iterations = int(option("--iterations"))
    header = json.dumps({"record": "header", "format": 1, "iterations": iterations, "learn_objects": 2})
    start = 0
    if STATE:
        with open(STATE) as stream:
            state = stream.read()
        try:
            lines = state.split("\\n")
            assert lines.pop() == "" and lines[0] == header
            parsed = [json.loads(line) for line in lines]
            assert parsed[-1]["record"] == "iteration"
            start = parsed[-1]["iteration"]
        except (AssertionError, ValueError, KeyError):
            if mode != "accept_bad_state":
                sys.stderr.write("(TCatBoostException) reference_dump.h:1: dump state: damaged\\n")
                sys.exit(1)
        else:
            if mode == "state_error":
                sys.stderr.write("(TCatBoostException) reference_dump.h:2: dump state: refused\\n")
                sys.exit(1)
            if mode == "step_from_scratch":
                start = 0
    if mode == "dump_short":
        iterations -= 1
    # The number of the end-to-end dump, counted across the two dump runs.
    count = 0
    if mode == "dump_unstable" and not STATE:
        with open(os.environ["FAKE_COUNTER"], "a+") as stream:
            stream.write("x")
            count = stream.tell()
    content = [header]
    for iteration in range(start + 1, iterations + 1):
        differs = (mode == "step_differs" and STATE and iteration == 3) or (count == 2 and iteration == 1)
        content += [json.dumps(record) for record in records(iteration, differs)]
    with open(DUMP, "w") as stream:
        stream.write("".join(line + "\\n" for line in content))


if arguments[0] == "fit":
    if "--depth" in arguments and mode != "accept_depth":
        sys.stderr.write("AN EXCEPTION OCCURRED. Capture()+26 (0x%s)\\n??+0 (0x%s)\\n\\n"
                         "(TCatBoostException) options.cpp:128: Maximum tree depth is 16\\n"
                         % (uuid.uuid4().hex, uuid.uuid4().hex))
        sys.exit(1)
    if mode == "crash":
        os.kill(os.getpid(), 9)
    if DUMP:
        dump()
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
             "leaf_values": [0.1, -0.1, 0.2 + drift, -0.2 - (0.5 if mode == "dump_changes_model" and DUMP else 0)]},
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


def read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def dump_lines(case):
    return gzip.decompress(read_bytes(os.path.join(case, "dump.jsonl.gz"))).decode().splitlines()


def tree(directory):
    """Every file under a directory with its content."""
    return {os.path.relpath(os.path.join(folder, file), directory): read_bytes(os.path.join(folder, file))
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
            {"image": {"image_id": IMAGE_ID}, "description": {"catboost": ENVIRONMENT["catboost"]},
             "instrumented": INSTRUMENTED}))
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
        errors, printed = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(errors), contextlib.redirect_stdout(printed):
            status = runner.main(list(arguments))
        self.errors = errors.getvalue()
        self.printed = printed.getvalue()
        return status

    def run_once(self, paths, image_id=IMAGE_ID, command="run", options=()):
        self.runs += 1
        output = self.path(f"run{self.runs}")
        os.makedirs(output)
        status = self.main(command, "--data", self.data, "--catboost", self.catboost,
                           "--environment", self.path("environment.json"), "--image-id", image_id,
                           "--output", output, *options, *paths)
        return status, output

    def publish(self, first, second, *dumps):
        options = ["--first-dump", dumps[0], "--second-dump", dumps[1]] if dumps else []
        return self.main("publish", "--first", first, "--second", second, "--target", self.target,
                         "--lock", self.path("reference.lock"), *options)

    def fixtures(self, *paths, image_id=IMAGE_ID, instrumented_id=INSTRUMENTED_ID, options=()):
        """The whole pipeline, as run.sh drives it; returns the exit code."""
        paths = list(paths or [self.case()])
        commands = [("run", image_id)]
        if self.main("dumped", *options, *paths) == 0 and self.printed:
            commands.append(("dump", instrumented_id))
        outputs = []
        for command, image in commands:
            for _ in range(2):
                status, output = self.run_once(paths, image, command, options)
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


class DumpTestCase(RunnerTestCase):
    def setUp(self):
        super().setUp()
        self.description["parameters"]["fit"]["iterations"] = 3
        self.description["dump"] = True

    def fail(self, mode, *fragments):
        with mock.patch.dict(os.environ, FAKE_MODE=mode):
            status = self.fixtures()

        self.assert_nothing_written(status, 1, *fragments)


class DumpTests(DumpTestCase):
    def test_writes_the_state_of_every_iteration_and_every_split_choice(self):
        status = self.fixtures()

        self.assertEqual(0, status, self.errors)
        case = os.path.join(self.target, "case")
        self.assertEqual(["dump.jsonl.gz", "leaf_indexes.tsv", "manifest.json", "model.json", "predictions.tsv"],
                         sorted(os.listdir(case)))
        records = [json.loads(line) for line in dump_lines(case)]
        self.assertEqual(["header", *["split", "iteration"] * 3], [record["record"] for record in records])
        self.assertEqual([1, 2, 3], [record["iteration"] for record in records if record["record"] == "iteration"])
        manifest = json.loads(read(os.path.join(case, "manifest.json")))
        self.assertEqual(IMAGE_ID, manifest["reference"]["image_id"])
        self.assertEqual({"image_id": INSTRUMENTED_ID, "binary_sha256": "b" * 64, "patch_sha256": "d" * 64},
                         manifest["instrumented"])
        self.assertEqual({"file": "dump.jsonl.gz", "format": 1}, manifest["dump"])
        for file, digest in manifest["outputs"].items():
            self.assertEqual(hashlib.sha256(read_bytes(os.path.join(case, file))).hexdigest(), digest)
        self.assertEqual(4, len(manifest["outputs"]))

    def test_the_compressed_dump_has_no_time_and_a_second_generation_changes_nothing(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        before = tree(self.target)

        status = self.fixtures()

        self.assertEqual(0, status, self.errors)
        self.assertEqual(before, tree(self.target))
        self.assertEqual(bytes(4), before[os.path.join("case", "dump.jsonl.gz")][4:8])

    def test_a_case_without_a_dump_has_none_and_needs_no_instrumented_image(self):
        del self.description["dump"]

        status = self.fixtures(instrumented_id="unused")

        self.assertEqual(0, status, self.errors)
        self.assertEqual("", self.printed.replace("case: written\n", ""))
        manifest = json.loads(read(os.path.join(self.target, "case", "manifest.json")))
        self.assertNotIn("instrumented", manifest)
        self.assertNotIn("dump", manifest)

    def test_dump_variables_of_the_caller_do_not_reach_the_reference_runs(self):
        leaked = self.path("leaked.jsonl")

        with mock.patch.dict(os.environ, CATBOOST_REFERENCE_DUMP=leaked, CATBOOST_REFERENCE_DUMP_STATE=leaked):
            status, _ = self.run_once([self.case()])

        self.assertEqual(0, status, self.errors)
        self.assertFalse(os.path.exists(leaked))

    def test_dump_all_dumps_every_case_expected_to_succeed(self):
        del self.description["dump"]
        succeeding = self.case("succeeding")
        failing = self.error_case("failing")

        status = self.fixtures(succeeding, failing, options=("--dump-all",))

        self.assertEqual(0, status, self.errors)
        self.assertIn("dump.jsonl.gz", os.listdir(os.path.join(self.target, "succeeding")))
        self.assertEqual(["error.json", "manifest.json"], sorted(os.listdir(os.path.join(self.target, "failing"))))

    def test_dumped_prints_only_the_descriptions_that_need_a_dump(self):
        dumped = self.case("with")
        del self.description["dump"]
        plain = self.case("without")

        status = self.main("dumped", plain, dumped)

        self.assertEqual((0, f"{dumped}\n"), (status, self.printed))

    def test_dump_all_rejects_a_case_without_iterations_before_anything_runs(self):
        del self.description["dump"]
        del self.description["parameters"]["fit"]["iterations"]

        status = self.main("dumped", "--dump-all", self.case())

        self.assertEqual((2, ""), (status, self.printed))
        self.assertIn("case.json: a dump needs the integer parameter 'iterations'", self.errors)

    def test_a_dump_needs_a_flag_a_success_and_a_number_of_iterations(self):
        for change, message in (({"dump": 1}, "dump must be true or false"),
                                ({"expected": {"outcome": "error"}}, "a dump needs expected.outcome success"),
                                ({"parameters": {"fit": {"loss_function": "RMSE"},
                                                 "prediction_types": ["RawFormulaVal"]}},
                                 "a dump needs the integer parameter 'iterations'")):
            with self.subTest(message=message):
                status = self.fixtures(self.case(description={**self.description, **change}))

                self.assert_nothing_written(status, 2, message)


class IncompleteDumpTests(DumpTestCase):
    def test_fewer_iteration_records_than_iterations_fail_with_case_and_iteration(self):
        self.fail("dump_short", "case: iteration 3: no iteration record, 2 of 3")

    def test_an_unmarked_chosen_split_fails_with_case_and_iteration(self):
        self.fail("dump_unmarked", "case: iteration 2, depth 0: the chosen split is not marked")

    def test_a_tree_that_is_not_the_chosen_splits_is_incomplete(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        lines = dump_lines(os.path.join(self.target, "case"))
        record = json.loads(lines[2])
        record["tree"]["splits"] = []
        lines[2] = json.dumps(record)

        with self.assertRaisesRegex(runner.RunnerError, "iteration 1: the tree is not made of the chosen splits"):
            runner.check_dump(lines, 3)


class InstrumentationChangeTests(DumpTestCase):
    def test_a_result_that_instrumentation_changed_fails_with_file_and_difference(self):
        self.fail("dump_changes_model", "instrumentation changed the result: case/model.json: line ")

    def test_dumps_that_differ_between_the_two_runs_fail(self):
        with mock.patch.dict(os.environ, FAKE_COUNTER=self.path("counter")):
            self.fail("dump_unstable", "not reproducible: case/dump.jsonl.gz: line 3")

    def test_publish_refuses_a_case_that_asks_for_a_dump_without_one(self):
        runs = [self.run_once([self.case()])[1] for _ in range(2)]

        status = self.publish(*runs)

        self.assert_nothing_written(status, 1, "no dumps of case")


class InstrumentedImageTests(DumpTestCase):
    def test_publish_refuses_dumps_of_another_image(self):
        other = "sha256:" + "4" * 64

        status = self.fixtures(instrumented_id=other)

        self.assert_nothing_written(status, 2, f"expected {INSTRUMENTED_ID}", f"actual {other}")

    def run_sh(self, docker_script, *arguments):
        docker = self.path("bin", "docker")
        write(docker, f'#!/bin/sh\necho "$@" >> "{self.path("docker.log")}"\n{docker_script}\n')
        os.chmod(docker, 0o755)
        environment = {**os.environ, "PATH": f"{os.path.dirname(docker)}{os.pathsep}{os.environ['PATH']}",
                       "CATBOOST_REFERENCE_CACHE": self.path("cache")}
        return subprocess.run([shutil.which("bash"), os.path.join(REFERENCE, "run.sh"), *arguments],
                              env=environment, capture_output=True, text=True)

    def test_run_sh_does_not_start_with_an_instrumented_image_other_than_the_locked_one(self):
        lock = json.loads(read(os.path.join(REFERENCE, "reference.lock")))
        locked = lock["instrumented"]["instrumented_image_id"]
        other = "sha256:" + "2" * 64

        result = self.run_sh(f'case "$*" in *instrumented*) echo {other};; *) echo {lock["image"]["image_id"]};; esac')

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn(f"expected {locked}", result.stderr)
        self.assertIn(f"actual {other}", result.stderr)
        self.assertEqual(["image", "image"], [line.split()[0] for line in read(self.path("docker.log")).splitlines()])

    def test_run_sh_refuses_to_dump_into_the_repository(self):
        result = self.run_sh("exit 1", "--dump", os.path.join(REFERENCE, "dumps"))

        self.assertEqual(2, result.returncode)
        self.assertIn("outside the repository", result.stderr)
        self.assertFalse(os.path.exists(self.path("docker.log")))


class StepModeTests(DumpTestCase):
    def test_an_iteration_that_differs_after_a_state_fails_with_k_and_difference(self):
        self.fail("step_differs", "case: step mode: k=2: iteration 3 differs", "line 3, column ")

    def test_a_training_that_ignores_the_state_fails(self):
        self.fail("step_from_scratch", "case: step mode: k=1: iteration 2 differs", '"iteration": 1')

    def test_a_failure_to_train_from_a_state_fails_with_k_and_the_reference_message(self):
        self.fail("state_error", "case: step mode: k=1: fit failed", "dump state: refused")


class BadStateTests(DumpTestCase):
    def test_a_reference_that_trains_from_a_damaged_state_fails(self):
        self.fail("accept_bad_state", "case: bad state (cut inside a line): the reference trained")

    def test_the_damaged_states_are_cut_damaged_and_foreign(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        lines = dump_lines(os.path.join(self.target, "case"))
        state = "".join(line + "\n" for line in lines[:3])

        damaged = runner._damaged_states(lines, 2)

        self.assertEqual(["cut inside a line", "a damaged record", "a header of other data"], list(damaged))
        self.assertNotIn(state, damaged.values())
        self.assertFalse(damaged["cut inside a line"].endswith("\n"))


class DumpCheckModeTests(DumpTestCase):
    def test_check_compares_another_build_without_the_dump(self):
        self.assertEqual(0, self.fixtures(), self.errors)
        before = tree(self.target)
        _, first = self.run_once([self.case()], "sha256:" + "2" * 64)
        _, second = self.run_once([self.case()], "sha256:" + "2" * 64)

        status = self.main("check", "--first", first, "--second", second, "--committed", self.target)

        self.assertEqual(0, status, self.errors)
        self.assertEqual(before, tree(self.target))


class InstrumentedLockTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        self.lock = os.path.join(self.root, "reference.lock")
        self.content = {"image": {"image_id": IMAGE_ID, "published_digest": "sha256:published"},
                        "description": ENVIRONMENT, "release_comparison": {"result": "match"}}
        write(self.lock, json.dumps(self.content))
        self.description = os.path.join(self.root, "description.json")
        write(self.description, json.dumps({**ENVIRONMENT, "catboost": {**ENVIRONMENT["catboost"],
                                                                        "binary_sha256": "e" * 64}}))
        self.patch = os.path.join(self.root, "upstream.patch")
        write(self.patch, "patch\n")

    def lock_py(self, *arguments):
        return subprocess.run([sys.executable, os.path.join(REFERENCE, "lock.py"), "--lock", self.lock, *arguments],
                              capture_output=True, text=True)

    def record(self, image_id=INSTRUMENTED_ID, base=IMAGE_ID):
        return self.lock_py("instrumented", "--description", self.description, "--image-id", image_id,
                            "--base-image-id", base, "--patch", self.patch)

    def verify(self, **changes):
        version = os.path.join(self.root, "version.txt")
        write(version, f"Commit: {ENVIRONMENT['catboost']['sha']}\n")
        arguments = {"description": self.description, "image-id": INSTRUMENTED_ID, "version-output": version,
                     "patch": self.patch, "image-patch-sha256": hashlib.sha256(b"patch\n").hexdigest(), **changes}
        return self.lock_py("verify", "--instrumented",
                            *(text for key, value in arguments.items() for text in (f"--{key}", value)))

    def test_adds_the_section_and_leaves_the_rest(self):
        result = self.record()

        self.assertEqual(0, result.returncode, result.stderr)
        content = json.loads(read(self.lock))
        self.assertEqual({"instrumented_tag": "v1.2.10-instrumented", "instrumented_image_id": INSTRUMENTED_ID,
                          "instrumented_base_image_id": IMAGE_ID, "instrumented_binary_sha256": "e" * 64,
                          "instrumented_patch_sha256": hashlib.sha256(b"patch\n").hexdigest(),
                          "instrumented_published_digest": None}, content.pop("instrumented"))
        self.assertEqual(self.content, content)

    def test_refuses_an_image_built_on_another_base(self):
        result = self.record(base="sha256:" + "2" * 64)

        self.assertEqual(1, result.returncode)
        self.assertNotIn("instrumented", json.loads(read(self.lock)))

    def test_keeps_the_record_of_a_published_instrumented_image(self):
        self.record()
        content = json.loads(read(self.lock))
        content["instrumented"]["instrumented_published_digest"] = "sha256:published"
        write(self.lock, json.dumps(content))

        result = self.record(image_id="sha256:" + "5" * 64)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(content, json.loads(read(self.lock)))

    def test_verify_accepts_the_recorded_image_and_names_what_differs(self):
        self.record()

        self.assertEqual(0, self.verify().returncode, self.verify().stderr)
        for change, field in (({"image-id": "sha256:other"}, "instrumented.instrumented_image_id"),
                              ({"image-patch-sha256": "f" * 64}, "upstream.patch in the image")):
            with self.subTest(field=field):
                result = self.verify(**change)

                self.assertEqual(1, result.returncode)
                self.assertIn(f"mismatch: {field}", result.stderr)


class CommittedDescriptionTests(unittest.TestCase):
    def test_every_committed_description_is_valid_and_has_fixtures(self):
        cases = os.path.join(REFERENCE, "cases")

        fixtures = os.path.join(os.path.dirname(REFERENCE), "tests", "TestData")

        names = sorted(os.listdir(cases))

        self.assertEqual(sorted(f"{case}.json" for case in os.listdir(fixtures)), names)
        for name in names:
            with self.subTest(name=name):
                runner.validate_description(json.loads(read(os.path.join(cases, name))))

    def test_every_committed_dump_is_complete_and_only_dump_cases_have_one(self):
        cases = os.path.join(REFERENCE, "cases")
        fixtures = os.path.join(os.path.dirname(REFERENCE), "tests", "TestData")
        dumps = 0
        for name in sorted(os.listdir(cases)):
            with self.subTest(name=name):
                description = json.loads(read(os.path.join(cases, name)))
                case = os.path.join(fixtures, os.path.splitext(name)[0])

                present = os.path.exists(os.path.join(case, "dump.jsonl.gz"))

                self.assertEqual(description.get("dump", False), present)
                if present:
                    dumps += 1
                    runner.check_dump(dump_lines(case), description["parameters"]["fit"]["iterations"])
        self.assertEqual(2, dumps)


if __name__ == "__main__":
    unittest.main()
