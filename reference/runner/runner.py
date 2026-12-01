#!/usr/bin/env python3
"""Runs test descriptions with the reference CLI and writes golden fixtures.

`run` executes inside the reference container and writes raw results of every
selected description. `dump` executes inside the instrumented container: it dumps
the training of every description that asks for it, checks that the dump is
complete and that training from the state after any iteration repeats the next
one. `publish` takes the results of two independent runs (and of two independent
dumps), checks that they are identical, that instrumentation changed nothing, and
is the only writer of the fixtures. `check` compares two runs of another image
with the committed fixtures and writes nothing. `dumped` prints the descriptions
that need a dump. Expected values come only from the reference binaries (AD-10).

Exit code: 0 success, 1 the reference results are not acceptable (unexpected
outcome, runs differ, reconstruction mismatch, incomplete dump, instrumentation
changed a result, step mode differs), 2 the run could not be done (invalid
description, input mismatch, foreign image).
"""

import argparse
import gzip
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "compare"))

import compare  # noqa: E402  (the path of the sibling module is set above)

REQUIRED_FIELDS = ("dataset", "operation", "parameters", "seed", "backend", "threads", "expected",
                   "comparison_policy")
OPTIONAL_FIELDS = ("dump",)
OPERATIONS = ("fit",)
BACKENDS = ("cpu",)
COMPARISON_POLICIES = ("ad22",)
OUTCOMES = ("success", "error")
FILE_ROLES = ("learn", "test", "column_description")

# Set only by their own description fields.
FIELD_PARAMETERS = frozenset({"random_seed", "seed", "thread_count", "threads", "task_type", "backend"})

# Parameters that name files: inputs without a SHA-256 or outputs the runner owns.
FILE_PARAMETERS = frozenset({"cd", "column_description", "model_format", "learn_group_weights",
                             "test_group_weights", "init_model"})
FILE_PARAMETER_SUFFIXES = ("_file", "_set", "_path", "_dir", "_pairs", "_baseline", "_graph", "_timestamps", "_log")

LEAF_MODEL_RULE = "model.json with every leaf value replaced by its leaf number, scale 1, bias 0"

# `calc` prints at most this many significant digits.
PRINTED_DIGITS = 10

# The first line of the message that the CLI prints after an optional backtrace.
ERROR_MESSAGE_LINE = re.compile(r"^\([\w:]+(?:<.*>)?\) ", re.MULTILINE)

# Manifest values that differ between two builds of the same reference commit.
BUILD_SPECIFIC_FIELDS = ("image_id", "binary_sha256")

# The instrumented binary reads these; with neither set it behaves as the reference.
DUMP_VARIABLE = "CATBOOST_REFERENCE_DUMP"
STATE_VARIABLE = "CATBOOST_REFERENCE_DUMP_STATE"
DUMP_FORMAT = 1
DUMP_FILE = "dump.jsonl.gz"
BUILD_FILE = "instrumented.json"
# Results that instrumentation must leave byte for byte as the reference wrote them.
UNCHANGED_FILES = ("model.json", "predictions.tsv", "leaf_indexes.tsv")


class RunnerError(Exception):
    exit_code = 1


class InputError(RunnerError):
    exit_code = 2


def _require(condition, message):
    if not condition:
        raise InputError(message)


def _object(value, where, keys, optional=()):
    """Requires a JSON object with all of `keys` and nothing else but `optional`."""
    _require(isinstance(value, dict), f"{where} must be an object")
    for key in keys:
        _require(key in value, f"missing field '{key}' in {where}")
    for key in value:
        _require(key in keys or key in optional, f"unknown field '{key}' in {where}")
    return value


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _unique_keys(pairs):
    keys = [key for key, _ in pairs]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    _require(not duplicates, f"duplicate field(s) {', '.join(duplicates)}")
    return dict(pairs)


def validate_description(description):
    _require(isinstance(description, dict), "the description must be an object")
    for field in REQUIRED_FIELDS:
        _require(field in description, f"missing required field '{field}'")
    _object(description, "the description", REQUIRED_FIELDS, OPTIONAL_FIELDS)

    operation = description["operation"]
    _require(operation in OPERATIONS, f"unknown operation '{operation}'")
    _require(description["backend"] in BACKENDS, f"unknown backend '{description['backend']}'")
    _require(description["comparison_policy"] in COMPARISON_POLICIES,
             f"unknown comparison_policy '{description['comparison_policy']}'")
    _require(_is_integer(description["seed"]) and description["seed"] >= 0, "seed must be a non-negative integer")
    _require(_is_integer(description["threads"]) and description["threads"] >= 1,
             "threads must be a positive integer")
    outcome = _object(description["expected"], "expected", ("outcome",))["outcome"]
    _require(outcome in OUTCOMES, f"unknown expected.outcome '{outcome}'")

    dataset = _object(description["dataset"], "dataset", ("name", "files"))
    _require(isinstance(dataset["name"], str) and dataset["name"], "dataset.name must be a non-empty string")
    for role, entry in _object(dataset["files"], "dataset.files", FILE_ROLES).items():
        where = f"dataset.files.{role}"
        path = _object(entry, where, ("path", "sha256"))["path"]
        _require(isinstance(path, str) and path and not os.path.isabs(path) and ".." not in path.split("/"),
                 f"{where}.path must be a relative path without '..'")
        _require(isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]),
                 f"{where}.sha256 must be 64 lowercase hexadecimal digits")

    parameters = _object(description["parameters"], "parameters", ("fit", "prediction_types"))
    fit = parameters["fit"]
    _require(isinstance(fit, dict), "parameters.fit must be an object")
    _require(isinstance(fit.get("loss_function"), str), "missing field 'loss_function' in parameters.fit")
    for key, value in fit.items():
        _require(re.fullmatch(r"[a-z][a-z0-9_]*", key), f"invalid parameter name '{key}'")
        _require(key not in FIELD_PARAMETERS,
                 f"parameter '{key}' is set only by the description fields seed, threads and backend")
        _require(key not in FILE_PARAMETERS and not key.endswith(FILE_PARAMETER_SUFFIXES),
                 f"parameter '{key}' names a file; files are described only in dataset.files")
        _require(isinstance(value, (str, int, float)) and not isinstance(value, bool),
                 f"parameter '{key}' must be a string or a number")
    types = parameters["prediction_types"]
    _require(isinstance(types, list) and all(isinstance(name, str) for name in types) and "RawFormulaVal" in types,
             "parameters.prediction_types must be a list of names that contains RawFormulaVal")

    dump = description.get("dump", False)
    _require(isinstance(dump, bool), "dump must be true or false")
    if dump:
        _require_dumpable(description)
    return description


def _require_dumpable(description):
    _require(description["expected"]["outcome"] == "success", "a dump needs expected.outcome success")
    iterations = description["parameters"]["fit"].get("iterations")
    _require(_is_integer(iterations) and iterations >= 1,
             "a dump needs the integer parameter 'iterations' in parameters.fit")


def _wants_dump(description, dump_all):
    """`dump_all` dumps every description that is expected to succeed."""
    wanted = description.get("dump", False) or (dump_all and description["expected"]["outcome"] == "success")
    if wanted:
        _require_dumpable(description)
    return wanted


def load_cases(paths, data):
    """Reads and validates every description and the SHA-256 of every input."""
    cases = []
    for path in paths:
        name, extension = os.path.splitext(os.path.basename(path))
        try:
            _require(extension == ".json" and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name),
                     "the file name must be <case>.json with <case> of a-z, 0-9, '-' and '_'")
            _require(name not in (case for case, _ in cases), f"case '{name}' is selected twice")
            with open(path, encoding="utf-8") as stream:
                description = validate_description(json.load(stream, object_pairs_hook=_unique_keys))
            for entry in description["dataset"]["files"].values():
                file = os.path.join(data, entry["path"])
                actual = compare._sha256(file) if os.path.isfile(file) else "<missing>"
                _require(actual == entry["sha256"],
                         f"input mismatch: {entry['path']}: expected {entry['sha256']}, actual {actual}")
        except (InputError, OSError, ValueError) as error:
            raise InputError(f"{os.path.basename(path)}: {error}") from error
        cases.append((name, description))
    return cases


def commands(description, data):
    """The CLI argument lists of a description: fit, calc and the leaf calc."""
    parameters = description["parameters"]
    files = {role: entry["path"] for role, entry in description["dataset"]["files"].items()}
    case = {"dataset": "", **files, "loss_function": parameters["fit"]["loss_function"],
            "prediction_type": ",".join(parameters["prediction_types"])}
    arguments = [text for key, value in parameters["fit"].items() if key != "loss_function"
                 for text in (f"--{key.replace('_', '-')}", str(value))]
    threads = str(description["threads"])
    arguments += ["--random-seed", str(description["seed"]), "-T", threads,
                  "--task-type", description["backend"].upper()]
    fit, calc = compare._commands(case, arguments, data)
    calc[calc.index("-T") + 1] = threads
    leaves = ["calc", "--model-file", "leaves.json", "--model-format", "Json",
              "--input-path", calc[calc.index("--input-path") + 1],
              "--column-description", calc[calc.index("--column-description") + 1],
              "-T", threads, "--prediction-type", "RawFormulaVal", "--eval-period", "1",
              "--output-path", "leaves.tsv"]
    return {"fit": fit, "calc": calc, "calc_leaves": leaves}


def normalize_model(model):
    """Removes the volatile fields; everything else is kept as the reference wrote it."""
    for field in compare.EXCLUDED_MODEL_FIELDS:
        *parents, key = field.split(".")
        node = model
        for parent in parents:
            node = node.get(parent, {})
        node.pop(key, None)
    return model


def _trees(model):
    """Yields (splits, leaf_values) and checks the layout the runner understands."""
    if "oblivious_trees" not in model:
        raise RunnerError("only symmetric trees are supported (no 'oblivious_trees' in the model)")
    dimension = len(model["scale_and_bias"][1])
    for index, tree in enumerate(model["oblivious_trees"]):
        splits = tree.get("splits") or []
        values = tree["leaf_values"]
        if len(values) != (1 << len(splits)) * dimension:
            raise RunnerError(f"tree {index}: {len(values)} leaf values for {len(splits)} splits "
                              f"and dimension {dimension}")
        yield splits, values


def leaf_model(model):
    """A copy of the model in which `calc` accumulates leaf numbers instead of leaf values."""
    dimension = len(model["scale_and_bias"][1])
    layout = list(_trees(model))  # checked before 'oblivious_trees' is read
    trees = [dict(tree, leaf_values=[position // dimension for position in range(len(values))])
             for tree, (_, values) in zip(model["oblivious_trees"], layout)]
    # Larger sums would not be printed exactly.
    if sum(len(tree["leaf_values"]) // dimension - 1 for tree in trees) >= 10 ** PRINTED_DIGITS:
        raise RunnerError("the model is too large to print sums of leaf numbers exactly")
    return dict(model, oblivious_trees=trees, scale_and_bias=[1, [0] * dimension])


def _table(text):
    rows = [line.split("\t") for line in text.splitlines()]
    if not rows or any(len(row) != len(rows[0]) for row in rows):
        raise RunnerError("`calc` printed no table or rows of different width")
    return rows[0], rows[1:]


def leaf_indexes(model, printed):
    """Returns (SampleId, [leaf of every tree]) from the cumulative sums of leaf numbers."""
    dimension = len(model["scale_and_bias"][1])
    sizes = [1 << len(splits) for splits, _ in _trees(model)]
    header, rows = _table(printed)
    if len(header) != 1 + len(sizes) * dimension:
        raise RunnerError(f"leaf calc: {len(header) - 1} columns for {len(sizes)} trees of dimension {dimension}")
    result = []
    for row in rows:
        previous = [0.0] * dimension
        leaves = []
        for tree, size in enumerate(sizes):
            sums = [float(text) for text in row[1 + tree * dimension:1 + (tree + 1) * dimension]]
            steps = {current - before for current, before in zip(sums, previous)}
            step = steps.pop()
            if steps or not step.is_integer() or not 0 <= step < size:
                raise RunnerError(f"leaf calc: object {row[0]}, tree {tree}: sums {sums} after {previous} "
                                  f"do not give one of {size} leaf numbers")
            leaves.append(int(step))
            previous = sums
        result.append((row[0], leaves))
    return result


def _printed_as(value, term_magnitude, terms, text):
    """Whether `text` is `value` within the printed precision and the rounding of the summation."""
    printed = float(text)
    if not (math.isfinite(value) and math.isfinite(printed)):
        return printed == value or (math.isnan(printed) and math.isnan(value))
    half_unit = 0.0 if value == 0 else 0.5 * 10.0 ** (math.floor(math.log10(abs(value))) - PRINTED_DIGITS + 1)
    return abs(value - printed) <= half_unit + terms * sys.float_info.epsilon * term_magnitude


def check_reconstruction(model, leaves, predictions):
    """Rebuilds raw predictions from the leaves and leaf values and checks the reference predictions."""
    scale, bias = model["scale_and_bias"]
    dimension = len(bias)
    trees = [values for _, values in _trees(model)]
    header, rows = _table(predictions)
    columns = [index for index, name in enumerate(header) if name.split(":")[0] == "RawFormulaVal"]
    if len(columns) != dimension or len(rows) != len(leaves):
        raise RunnerError(f"reconstruction: {len(columns)} raw columns and {len(rows)} rows of predictions "
                          f"for dimension {dimension} and {len(leaves)} objects")
    for row, (sample, indexes) in zip(rows, leaves):
        if row[0] != sample:
            raise RunnerError(f"reconstruction: object {row[0]} of the predictions is {sample} in the leaves")
        for component, column in enumerate(columns):
            values = [tree[leaf * dimension + component] for tree, leaf in zip(trees, indexes)]
            total = scale * math.fsum(values) + bias[component]
            magnitude = abs(scale) * math.fsum(map(abs, values)) + abs(bias[component])
            if not _printed_as(total, magnitude, len(values) + 2, row[column]):
                raise RunnerError(f"reconstruction mismatch: object {sample}, {header[column]}: "
                                  f"reference prints {row[column]}, leaves give {total!r}")


def error_message(stderr):
    """The reference message without the backtrace, whose addresses change between runs."""
    match = ERROR_MESSAGE_LINE.search(stderr)
    return (stderr[match.start():] if match else stderr).strip()


def _write_json(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(content, stream, indent=1, ensure_ascii=False)
        stream.write("\n")


def _write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def _environment(**variables):
    """The environment of a CLI call: nothing but `variables` turns instrumentation on."""
    inherited = {key: value for key, value in os.environ.items() if key not in (DUMP_VARIABLE, STATE_VARIABLE)}
    return {**inherited, **variables}


def _reference_steps(argument_lists, catboost, work, fit_variables=()):
    """Runs fit and calc; returns None, or the first step that the reference rejected."""
    for step in ("fit", "calc"):
        result = subprocess.run([catboost, *argument_lists[step]], cwd=work, capture_output=True, text=True,
                                errors="replace",
                                env=_environment(**(dict(fit_variables) if step == "fit" else {})))
        if result.returncode < 0:
            raise RunnerError(f"{step} was killed by signal {-result.returncode}\n{result.stderr[-4000:]}")
        if result.returncode != 0:
            return {"step": step, "exit_code": result.returncode, "message": error_message(result.stderr)}
    return None


def _write_results(argument_lists, catboost, work, output):
    """Writes the model, predictions and leaves of a finished fit and calc into `output`."""
    model = normalize_model(json.loads(compare._read(os.path.join(work, "train", "model.json"))))
    predictions = compare._read(os.path.join(work, "predictions.tsv"))
    _write_json(os.path.join(work, "leaves.json"), leaf_model(model))
    compare._run([catboost, *argument_lists["calc_leaves"]], work)
    leaves = leaf_indexes(model, compare._read(os.path.join(work, "leaves.tsv")))
    check_reconstruction(model, leaves, predictions)

    _write_json(os.path.join(output, "model.json"), model)
    _write_text(os.path.join(output, "predictions.tsv"), predictions)
    header = ["SampleId", *(f"Tree={tree}" for tree in range(compare.tree_count(model)))]
    lines = [header, *([sample, *map(str, indexes)] for sample, indexes in leaves)]
    _write_text(os.path.join(output, "leaf_indexes.tsv"), "".join("\t".join(line) + "\n" for line in lines))


def run_case(name, description, data, catboost, environment, image_id, work, output, dump_all=False):
    """Writes the raw results of one description into the new directory `output`."""
    os.makedirs(work)
    os.makedirs(output)
    argument_lists = commands(description, data)
    expected = description["expected"]["outcome"]
    try:
        error = _reference_steps(argument_lists, catboost, work)
    except RunnerError as failure:
        raise RunnerError(f"{name}: {failure}") from failure

    if expected == "error":
        if error is None:
            raise RunnerError(f"{name}: expected an error, the reference succeeded")
        _write_json(os.path.join(output, "error.json"), error)
        argument_lists = {step: argument_lists[step]
                          for step in ("fit", "calc")[:1 if error["step"] == "fit" else 2]}
    else:
        if error is not None:
            raise RunnerError(f"{name}: {error['step']} failed with exit code {error['exit_code']}: "
                              f"{error['message']}")
        try:
            _write_results(argument_lists, catboost, work, output)
        except (RunnerError, compare.RunError) as failure:
            raise RunnerError(f"{name}: {failure}") from failure
        except (ValueError, KeyError) as failure:
            raise InputError(f"{name}: {type(failure).__name__}: {failure}") from failure

    catboost_build = environment["catboost"]
    manifest = {
        "case": name,
        "reference": {
            "tag": catboost_build["tag"],
            "sha": catboost_build["sha"],
            "binary_reported_commit": catboost_build["binary_reported_commit"],
            "binary_sha256": catboost_build["binary_sha256"],
            "image_id": image_id,
        },
        "environment": {key: environment[key]
                        for key in ("platform", "compiler", "simd", "base_image", "backends")},
        "operation": description["operation"],
        "backend": description["backend"],
        "threads": description["threads"],
        "seed": description["seed"],
        "parameters": description["parameters"],
        "expected": description["expected"],
        "comparison_policy": description["comparison_policy"],
        "dataset": description["dataset"]["name"],
        "inputs": description["dataset"]["files"],
        "commands": {step: ["catboost", *arguments] for step, arguments in argument_lists.items()},
        "leaf_model": LEAF_MODEL_RULE if expected == "success" else None,
        "excluded_model_fields": list(compare.EXCLUDED_MODEL_FIELDS),
        "outputs": {file: compare._sha256(os.path.join(output, file)) for file in sorted(os.listdir(output))},
    }
    if _wants_dump(description, dump_all):
        # `publish` refuses the case without its dump and records the dump here.
        manifest["dump"] = {"file": DUMP_FILE, "format": DUMP_FORMAT}
    _write_json(os.path.join(output, "manifest.json"), manifest)


def run(paths, data, catboost, environment_file, image_id, output, dump_all=False):
    cases = load_cases(paths, data)
    environment = json.loads(compare._read(environment_file))
    with tempfile.TemporaryDirectory(prefix="runner-") as work:
        for name, description in cases:
            run_case(name, description, data, catboost, environment, image_id,
                     os.path.join(work, name), os.path.join(output, name), dump_all)
            print(f"{name}: done")


def _dump_lines(path):
    """The lines of a dump file, without their line ends."""
    if not os.path.isfile(path):
        raise RunnerError("the instrumented binary wrote no dump")
    with open(path, encoding="utf-8", newline="") as stream:
        content = stream.read()
    if not content.endswith("\n"):
        raise RunnerError("the dump is empty or cut inside a line")
    return content[:-1].split("\n")


def _check_split(record, where):
    """Requires the chosen split to be marked on the candidate it came from."""
    candidates = record["candidates"]
    for candidate in candidates:
        best = candidate["best"]
        scored = [entry[0] for feature in candidate["features"] for entry in feature["bins"]]
        if best is not None and best["bin"] not in scored:
            raise RunnerError(f"{where}: the best bin {best['bin']} of a candidate is not among its scored bins")
    marked = [candidate for candidate in candidates if candidate["chosen"]]
    if record["chosen"] is None:
        # No split is chosen only when no candidate has a score at all.
        if marked or any(candidate["best"] is not None for candidate in candidates):
            raise RunnerError(f"{where}: the chosen split is not marked")
    elif len(marked) != 1 or marked[0]["best"] is None or marked[0]["best"]["split"] != record["chosen"]:
        raise RunnerError(f"{where}: the chosen split is not marked")


def check_dump(lines, iterations):
    """Requires every split choice and the state of each of the `iterations` iterations.

    Returns the index of the line of each iteration record.
    """
    try:
        records = [json.loads(line) for line in lines]
        header = records[0]
        if (header["record"], header["format"], header["iterations"]) != ("header", DUMP_FORMAT, iterations):
            raise RunnerError(f"the dump does not start with a header of format {DUMP_FORMAT} "
                              f"for {iterations} iterations")
        ends = []
        splits = []
        for index, record in enumerate(records[1:], start=1):
            iteration = len(ends) + 1
            where = f"iteration {iteration}"
            if record["iteration"] != iteration or iteration > iterations:
                raise RunnerError(f"{where}: found a record of iteration {record['iteration']}")
            if record["record"] == "split":
                where = f"{where}, depth {len(splits)}"
                if record["depth"] != len(splits) or (splits and splits[-1]["chosen"] is None):
                    raise RunnerError(f"{where}: found a split choice of depth {record['depth']}")
                _check_split(record, where)
                splits.append(record)
                continue
            if record["record"] != "iteration" or not splits:
                raise RunnerError(f"{where}: no split choice before the iteration record")
            for key in ("rng", "approx", "tree", "leaf_values"):
                if key not in record:
                    raise RunnerError(f"{where}: the iteration record has no '{key}'")
            tree = [split["chosen"] for split in splits if split["chosen"] is not None]
            removed = splits[-1]["removed"]
            if removed is not None:
                del tree[removed["index"]]
            if tree != record["tree"]["splits"]:
                raise RunnerError(f"{where}: the tree is not made of the chosen splits")
            ends.append(index)
            splits = []
        if splits or len(ends) != iterations:
            raise RunnerError(f"iteration {len(ends) + 1}: no iteration record, "
                              f"{len(ends)} of {iterations} are in the dump")
        return ends
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise RunnerError(f"the dump cannot be read: {type(error).__name__}: {error}") from error


def _fit(argument_lists, catboost, work, **variables):
    os.makedirs(work)
    result = subprocess.run([catboost, *argument_lists["fit"]], cwd=work, capture_output=True, text=True,
                            errors="replace", env=_environment(**variables))
    if result.returncode < 0:
        raise RunnerError(f"fit was killed by signal {-result.returncode}\n{result.stderr[-4000:]}")
    return result


def check_step_mode(argument_lists, catboost, work, lines, ends):
    """For every k, training from the state after iteration k must repeat iteration k + 1."""
    for k in range(1, len(ends)):
        directory = os.path.join(work, f"step-{k}")
        state, dump = os.path.abspath(directory + ".state"), os.path.abspath(directory + ".jsonl")
        _write_text(state, "".join(line + "\n" for line in lines[:ends[k - 1] + 1]))
        result = _fit(argument_lists, catboost, directory, **{STATE_VARIABLE: state, DUMP_VARIABLE: dump})
        if result.returncode != 0:
            raise RunnerError(f"step mode: k={k}: fit failed: {error_message(result.stderr)}")
        # The header and the records of iteration k + 1; a training from scratch has iteration 1 there.
        expected = [lines[0], *lines[ends[k - 1] + 1:ends[k] + 1]]
        actual = _dump_lines(dump)[:len(expected)]
        if actual != expected:
            raise RunnerError(f"step mode: k={k}: iteration {k + 1} differs from the end-to-end training: "
                              f"{text_difference(chr(10).join(expected), chr(10).join(actual))}")


def _damaged_states(lines, end):
    """States that the instrumented binary must refuse, by name."""
    state = "".join(line + "\n" for line in lines[:end + 1])
    header = json.loads(lines[0])
    foreign = json.dumps(dict(header, learn_objects=header.get("learn_objects", 0) + 1))
    return {"cut inside a line": state[:-len(lines[end]) // 2],
            "a damaged record": "".join(line + "\n" for line in [*lines[:end], lines[end][1:]]),
            "a header of other data": foreign + state[len(lines[0]):]}


def check_bad_states(argument_lists, catboost, work, lines, ends):
    """A state that is damaged or belongs to another training must stop the reference with an error."""
    for number, (kind, state) in enumerate(_damaged_states(lines, ends[0]).items()):
        directory = os.path.join(work, f"bad-{number}")
        path, dump = os.path.abspath(directory + ".state"), os.path.abspath(directory + ".jsonl")
        _write_text(path, state)
        result = _fit(argument_lists, catboost, directory, **{STATE_VARIABLE: path, DUMP_VARIABLE: dump})
        if result.returncode == 0 or os.path.exists(dump):
            raise RunnerError(f"bad state ({kind}): the reference trained instead of reporting an error")


def _write_gzip(path, content):
    # No file name and no time in the gzip header: equal dumps give equal files.
    with open(path, "wb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed:
        compressed.write(content)


def dump_case(name, description, data, catboost, environment, image_id, work, output):
    """Writes the dump and the results of one training of the instrumented binary into `output`."""
    os.makedirs(work)
    os.makedirs(output)
    argument_lists = commands(description, data)
    try:
        full = os.path.join(work, "full")
        os.makedirs(full)
        dump = os.path.abspath(os.path.join(work, "dump.jsonl"))
        error = _reference_steps(argument_lists, catboost, full, {DUMP_VARIABLE: dump})
        if error is not None:
            raise RunnerError(f"instrumented {error['step']} failed with exit code {error['exit_code']}: "
                              f"{error['message']}")
        _write_results(argument_lists, catboost, full, output)
        lines = _dump_lines(dump)
        ends = check_dump(lines, description["parameters"]["fit"]["iterations"])
        if len(ends) > 1:
            check_step_mode(argument_lists, catboost, work, lines, ends)
            check_bad_states(argument_lists, catboost, work, lines, ends)
    except (RunnerError, compare.RunError) as failure:
        raise RunnerError(f"{name}: {failure}") from failure
    except (ValueError, KeyError) as failure:
        raise InputError(f"{name}: {type(failure).__name__}: {failure}") from failure

    _write_gzip(os.path.join(output, DUMP_FILE), _bytes(dump))
    _write_json(os.path.join(output, BUILD_FILE),
                {"image_id": image_id, "binary_sha256": environment["catboost"]["binary_sha256"]})


def dump(paths, data, catboost, environment_file, image_id, output, dump_all=False):
    cases = [case for case in load_cases(paths, data) if _wants_dump(case[1], dump_all)]
    environment = json.loads(compare._read(environment_file))
    with tempfile.TemporaryDirectory(prefix="runner-dump-") as work:
        for name, description in cases:
            dump_case(name, description, data, catboost, environment, image_id,
                      os.path.join(work, name), os.path.join(output, name))
            print(f"{name}: dumped")


def dumped(paths, dump_all=False):
    """Prints the descriptions that need a dump, so that run.sh knows whether to start one."""
    for path in paths:
        try:
            with open(path, encoding="utf-8") as stream:
                description = validate_description(json.load(stream, object_pairs_hook=_unique_keys))
            wanted = _wants_dump(description, dump_all)
        except (InputError, OSError, ValueError) as error:
            raise InputError(f"{os.path.basename(path)}: {error}") from error
        if wanted:
            print(path)


def _bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def _excerpt(line, column):
    return repr(line[max(0, column - 40):column + 80])


def text_difference(first, second):
    """Describes the first difference of two different texts."""
    left, right = first.split("\n"), second.split("\n")
    for number, (one, other) in enumerate(zip(left, right), start=1):
        if one != other:
            column = len(os.path.commonprefix([one, other]))
            return (f"line {number}, column {column + 1}: "
                    f"{_excerpt(one, column)} != {_excerpt(other, column)}")
    return f"line count {len(left)} != {len(right)}"


def _content(path):
    content = _bytes(path)
    return (gzip.decompress(content) if path.endswith(".gz") else content).decode("utf-8", "replace")


def directory_difference(first, second):
    """Returns None when both case directories are identical, else (file, first difference)."""
    left, right = sorted(os.listdir(first)), sorted(os.listdir(second))
    for file in sorted(set(left) ^ set(right)):
        return file, f"present only in the {'first' if file in left else 'second'} one"
    # The manifest comes last: its output hashes only repeat a difference of a file.
    for file in sorted(left, key=lambda name: (name == "manifest.json", name)):
        one, other = os.path.join(first, file), os.path.join(second, file)
        if _bytes(one) != _bytes(other):
            return file, text_difference(_content(one), _content(other))
    return None


def compare_runs(first, second):
    """Requires two independent runs to be identical, byte for byte; returns the case names."""
    left, right = sorted(os.listdir(first)), sorted(os.listdir(second))
    if not left or left != right:
        raise RunnerError(f"the runs have different cases: {left} != {right}")
    for name in left:
        difference = directory_difference(os.path.join(first, name), os.path.join(second, name))
        if difference:
            raise RunnerError(f"not reproducible: {name}/{difference[0]}: {difference[1]}")
    return left


def _manifest(directory):
    return json.loads(compare._read(os.path.join(directory, "manifest.json")))


def _add_dumps(names, first, first_dump, second_dump, lock):
    """Checks the dumps against the runs and the lock, then adds them to the results in `first`."""
    wanted = [name for name in names if "dump" in _manifest(os.path.join(first, name))]
    if not wanted and first_dump is None:
        return
    if first_dump is None or second_dump is None:
        raise RunnerError(f"no dumps of {', '.join(wanted)}")
    dumped_names = compare_runs(first_dump, second_dump)
    if dumped_names != wanted:
        raise RunnerError(f"the dumps are of other cases: {dumped_names} != {wanted}")

    instrumented = lock.get("instrumented")
    if instrumented is None:
        raise InputError("reference.lock records no instrumented image")
    for name in wanted:
        build = json.loads(compare._read(os.path.join(first_dump, name, BUILD_FILE)))
        for key, value in build.items():
            if instrumented[f"instrumented_{key}"] != value:
                raise InputError(f"{name}: instrumented {key} mismatch: expected "
                                 f"{instrumented[f'instrumented_{key}']} (reference.lock), actual {value}")
        for file in UNCHANGED_FILES:
            reference, changed = os.path.join(first, name, file), os.path.join(first_dump, name, file)
            if _bytes(reference) != _bytes(changed):
                raise RunnerError(f"instrumentation changed the result: {name}/{file}: "
                                  f"{text_difference(_content(reference), _content(changed))}")

    for name in wanted:
        directory = os.path.join(first, name)
        shutil.copyfile(os.path.join(first_dump, name, DUMP_FILE), os.path.join(directory, DUMP_FILE))
        build = json.loads(compare._read(os.path.join(first_dump, name, BUILD_FILE)))
        manifest = _manifest(directory)
        manifest["instrumented"] = {**build, "patch_sha256": instrumented["instrumented_patch_sha256"]}
        manifest["outputs"][DUMP_FILE] = compare._sha256(os.path.join(directory, DUMP_FILE))
        manifest["outputs"] = dict(sorted(manifest["outputs"].items()))
        _write_json(os.path.join(directory, "manifest.json"), manifest)


def publish(first, second, target, lock_file, first_dump=None, second_dump=None):
    """Writes the fixtures of two identical runs of the locked image; all cases or none."""
    names = compare_runs(first, second)
    lock = json.loads(compare._read(lock_file))
    expected = {**{key: lock["description"]["catboost"][key]
                   for key in ("sha", "binary_reported_commit", "binary_sha256")},
                "image_id": lock["image"]["image_id"]}
    for name in names:
        reference = _manifest(os.path.join(first, name))["reference"]
        for key, value in expected.items():
            if reference[key] != value:
                raise InputError(f"{name}: {key} mismatch: expected {value} (reference.lock), "
                                 f"actual {reference[key]}")
    _add_dumps(names, first, first_dump, second_dump, lock)

    target = os.path.abspath(target)
    os.makedirs(target, exist_ok=True)
    changed = [name for name in names
               if not os.path.isdir(os.path.join(target, name))
               or directory_difference(os.path.join(target, name), os.path.join(first, name))]
    staging = tempfile.mkdtemp(prefix=".fixtures-", dir=os.path.dirname(target))
    replaced = []
    try:
        for name in changed:
            shutil.copytree(os.path.join(first, name), os.path.join(staging, "new", name))
        os.makedirs(os.path.join(staging, "old"), exist_ok=True)
        try:
            for name in changed:
                destination = os.path.join(target, name)
                backup = os.path.join(staging, "old", name) if os.path.isdir(destination) else None
                if backup:
                    os.rename(destination, backup)
                replaced.append((destination, backup))
                os.rename(os.path.join(staging, "new", name), destination)
        except BaseException:
            for destination, backup in reversed(replaced):
                shutil.rmtree(destination, ignore_errors=True)
                if backup:
                    os.rename(backup, destination)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    for name in names:
        print(f"{name}: {'written' if name in changed else 'unchanged'}")


def _comparable(directory, scratch):
    """A copy of a case directory without what differs between builds or only a dump gives."""
    shutil.copytree(directory, scratch)
    manifest = _manifest(scratch)
    for key in BUILD_SPECIFIC_FIELDS:
        manifest["reference"].pop(key, None)
    # A check runs no dump: another build is compared by its results.
    manifest.pop("dump", None)
    manifest.pop("instrumented", None)
    manifest["outputs"].pop(DUMP_FILE, None)
    if os.path.exists(os.path.join(scratch, DUMP_FILE)):
        os.remove(os.path.join(scratch, DUMP_FILE))
    _write_json(os.path.join(scratch, "manifest.json"), manifest)
    return scratch


def check(first, second, committed):
    """Compares two identical runs of another build with the committed fixtures; writes nothing."""
    names = compare_runs(first, second)
    for name in names:
        fixtures = os.path.join(committed, name)
        if not os.path.isdir(fixtures):
            raise RunnerError(f"{name}: no committed fixtures in {committed}")
        with tempfile.TemporaryDirectory(prefix="runner-check-") as scratch:
            difference = directory_difference(_comparable(fixtures, os.path.join(scratch, "committed")),
                                              _comparable(os.path.join(first, name), os.path.join(scratch, "run")))
        if difference:
            raise RunnerError(f"differs from the committed fixtures: {name}/{difference[0]}: {difference[1]}")
        print(f"{name}: matches the committed fixtures")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands_parser = parser.add_subparsers(dest="command", required=True)

    for name, binary in (("run", "reference CLI"), ("dump", "instrumented reference CLI")):
        command = commands_parser.add_parser(name)
        command.add_argument("--data", required=True, help="root of the input paths (upstream source)")
        command.add_argument("--catboost", required=True, help=binary)
        command.add_argument("--environment", required=True, help="output of the image's describe.sh")
        command.add_argument("--image-id", required=True)
        command.add_argument("--output", required=True, help="empty directory for the raw results")
        command.add_argument("--dump-all", action="store_true", help="dump every case expected to succeed")
        command.add_argument("descriptions", nargs="+")

    command = commands_parser.add_parser("dumped")
    command.add_argument("--dump-all", action="store_true")
    command.add_argument("descriptions", nargs="+")

    for name, last in (("publish", "--target"), ("check", "--committed")):
        command = commands_parser.add_parser(name)
        command.add_argument("--first", required=True)
        command.add_argument("--second", required=True)
        command.add_argument(last, required=True)
        if name == "publish":
            command.add_argument("--lock", required=True)
            command.add_argument("--first-dump")
            command.add_argument("--second-dump")

    args = parser.parse_args(argv)
    try:
        if args.command in ("run", "dump"):
            {"run": run, "dump": dump}[args.command](args.descriptions, args.data, args.catboost, args.environment,
                                                     args.image_id, args.output, args.dump_all)
        elif args.command == "dumped":
            dumped(args.descriptions, args.dump_all)
        elif args.command == "publish":
            publish(args.first, args.second, args.target, args.lock, args.first_dump, args.second_dump)
        else:
            check(args.first, args.second, args.committed)
    except RunnerError as error:
        print(f"runner: {error}", file=sys.stderr)
        return error.exit_code
    except (OSError, ValueError, KeyError, compare.RunError) as error:
        print(f"runner: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
