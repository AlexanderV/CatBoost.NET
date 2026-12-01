#!/usr/bin/env python3
"""One-off check of the reference build against the official release CLI (C++ vs C++).

Both binaries train the same cases and predict the test sets; the JSON models and
the prediction files are compared. Not the C# conformance comparison (AD-22 has a
single implementation of that in CatBoost.Conformance).

Exit code: 0 all cases match, 1 divergence, 2 the comparison could not be run.
"""

import argparse
import hashlib
import json
import math
import os
import shlex
import subprocess
import sys

RELATIVE_TOLERANCE = 1e-9

# Values under these model keys are compared with the tolerance; everything else is exact.
TOLERANT_MODEL_KEYS = frozenset({"leaf_values", "leaf_weights"})

# Prediction columns compared with the tolerance (the name before ':'); the rest is exact.
TOLERANT_COLUMNS = frozenset({"RawFormulaVal", "Probability"})

# Volatile model metadata (version, time, paths): never compared.
EXCLUDED_MODEL_FIELDS = (
    "model_info.catboost_version_info",
    "model_info.model_guid",
    "model_info.output_options",
    "model_info.train_finish_time",
)

# Walk order, so that the first divergence is the earliest stage: borders, trees, rest.
KEY_ORDER = ("features_info", "oblivious_trees", "trees", "splits", "scale_and_bias", "ctr_data")


class Comparison:
    """Counts compared values and remembers the first divergence."""

    def __init__(self):
        self.values = 0
        self.max_relative_difference = 0.0
        self.divergences = 0
        self.first_divergence = None

    @property
    def matches(self):
        return self.divergences == 0

    def diverge(self, location, expected, actual):
        self.divergences += 1
        if self.first_divergence is None:
            self.first_divergence = {"location": location, "expected": expected, "actual": actual}

    def exact(self, location, expected, actual):
        self.values += 1
        if _is_number(expected) and _is_number(actual):
            if not (expected == actual or (_is_nan(expected) and _is_nan(actual))):
                self.diverge(location, expected, actual)
        elif type(expected) is not type(actual) or expected != actual:
            self.diverge(location, expected, actual)

    def tolerant(self, location, expected, actual):
        """|a - b| <= tol * max(|a|, |b|); NaN and +-Inf must match by kind."""
        self.values += 1
        if not (_is_number(expected) and _is_number(actual)):
            self.diverge(location, expected, actual)
            return
        if not (math.isfinite(expected) and math.isfinite(actual)):
            if not (expected == actual or (_is_nan(expected) and _is_nan(actual))):
                self.diverge(location, expected, actual)
            return
        if expected == actual:
            return
        difference = abs(expected - actual)
        scale = max(abs(expected), abs(actual))
        self.max_relative_difference = max(self.max_relative_difference, difference / scale)
        if difference > RELATIVE_TOLERANCE * scale:
            self.diverge(location, expected, actual)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_nan(value):
    return isinstance(value, float) and math.isnan(value)


def _key_rank(key):
    return KEY_ORDER.index(key) if key in KEY_ORDER else len(KEY_ORDER)


def _walk(comparison, location, expected, actual, tolerant):
    if isinstance(expected, dict) and isinstance(actual, dict):
        keys = sorted(set(expected) | set(actual), key=lambda key: (_key_rank(key), key))
        for key in keys:
            child = f"{location}.{key}" if location else key
            if child in EXCLUDED_MODEL_FIELDS:
                continue
            if key not in expected or key not in actual:
                comparison.diverge(child, "present" if key in expected else "absent",
                                   "present" if key in actual else "absent")
                continue
            _walk(comparison, child, expected[key], actual[key], tolerant or key in TOLERANT_MODEL_KEYS)
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            comparison.diverge(f"{location} (length)", len(expected), len(actual))
        for index, (left, right) in enumerate(zip(expected, actual)):
            _walk(comparison, f"{location}[{index}]", left, right, tolerant)
    elif tolerant:
        comparison.tolerant(location, expected, actual)
    else:
        comparison.exact(location, expected, actual)


def compare_models(expected, actual, comparison=None):
    """Compares two parsed JSON models; `expected` is the release model."""
    comparison = comparison or Comparison()
    _walk(comparison, "", expected, actual, False)
    return comparison


def _parse_number(text):
    try:
        return float(text)
    except ValueError:
        return text


def compare_predictions(expected, actual, comparison=None):
    """Compares two `catboost calc` outputs (TSV with a header line)."""
    comparison = comparison or Comparison()
    expected_rows = [line.split("\t") for line in expected.splitlines()]
    actual_rows = [line.split("\t") for line in actual.splitlines()]
    if not expected_rows or not actual_rows or expected_rows[0] != actual_rows[0]:
        comparison.diverge("predictions header",
                           expected_rows[0] if expected_rows else None, actual_rows[0] if actual_rows else None)
        return comparison
    header = expected_rows[0]
    if len(expected_rows) != len(actual_rows):
        comparison.diverge("predictions row count", len(expected_rows) - 1, len(actual_rows) - 1)
    for row, (left, right) in enumerate(zip(expected_rows[1:], actual_rows[1:])):
        if len(left) != len(header) or len(right) != len(header):
            comparison.diverge(f"predictions row {row} (columns)", len(left), len(right))
            continue
        for column, name in enumerate(header):
            location = f"predictions row {row}, column {name}"
            if name.split(":")[0] in TOLERANT_COLUMNS:
                comparison.tolerant(location, _parse_number(left[column]), _parse_number(right[column]))
            else:
                comparison.exact(location, left[column], right[column])
    return comparison


def printed_digits(predictions):
    """Largest number of significant digits among the tolerant prediction columns."""
    rows = [line.split("\t") for line in predictions.splitlines()]
    header = rows[0] if rows else []
    columns = [index for index, name in enumerate(header) if name.split(":")[0] in TOLERANT_COLUMNS]
    digits = 0
    for row in rows[1:]:
        for column in (column for column in columns if column < len(row)):
            mantissa = row[column].lower().split("e")[0]
            digits = max(digits, len("".join(c for c in mantissa if c.isdigit()).lstrip("0")))
    return digits


def tree_count(model):
    return len(model.get("oblivious_trees", model.get("trees", [])))


class RunError(Exception):
    pass


def _run(command, directory):
    result = subprocess.run(command, cwd=directory, capture_output=True, text=True, errors="replace")
    if result.returncode != 0:
        output = (result.stdout + result.stderr).strip()
        raise RunError(f"command failed with exit code {result.returncode}: {shlex.join(command)}\n{output[-4000:]}")
    return result.stdout


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read(path):
    with open(path, encoding="utf-8") as stream:
        return stream.read()


def _commands(case, fit_arguments, data):
    """The fit and calc argument lists; identical for both binaries."""
    folder = os.path.join(data, case["dataset"])
    description = os.path.join(folder, case["column_description"])
    fit = ["fit", "--learn-set", os.path.join(folder, case["learn"]), "--column-description", description,
           "--loss-function", case["loss_function"], *fit_arguments,
           "--model-format", "CatboostBinary,Json", "--model-file", "model", "--train-dir", "train"]
    calc = ["calc", "--model-file", "train/model.bin", "--input-path", os.path.join(folder, case["test"]),
            "--column-description", description, "-T", "1", "--prediction-type", case["prediction_type"],
            "--output-path", "predictions.tsv"]
    return fit, calc


def run_case(case, fit_arguments, binaries, data, work):
    fit, calc = _commands(case, fit_arguments, data)
    outputs = {}
    for role, binary in binaries.items():
        directory = os.path.join(work, case["name"], role)
        os.makedirs(directory)
        _run([binary, *fit], directory)
        _run([binary, *calc], directory)
        outputs[role] = (json.loads(_read(os.path.join(directory, "train", "model.json"))),
                         _read(os.path.join(directory, "predictions.tsv")))

    (release_model, release_predictions), (reference_model, reference_predictions) = (
        outputs["release"], outputs["reference"])
    model = compare_models(release_model, reference_model)
    predictions = compare_predictions(release_predictions, reference_predictions)
    folder = os.path.join(data, case["dataset"])
    return {
        "name": case["name"],
        "case": case,
        "files": {name: _sha256(os.path.join(folder, name))
                  for name in (case["learn"], case["test"], case["column_description"])},
        "fit": fit,
        "calc": calc,
        "trees": (tree_count(release_model), tree_count(reference_model)),
        "rows": len(release_predictions.splitlines()) - 1,
        "digits": max(printed_digits(release_predictions), printed_digits(reference_predictions)),
        "model": model,
        "predictions": predictions,
    }


def _verdict(matches):
    return "збіг" if matches else "РОЗБІЖНІСТЬ"


def _matches(case):
    return case["model"].matches and case["predictions"].matches


def render_report(context, cases):
    matches = all(_matches(case) for case in cases)
    lines = [
        "# Звірка еталонної збірки з офіційним CLI релізу v1.2.10",
        "",
        "Файл записує `reference/compare.sh`; вручну його не редагують.",
        "",
        f"**Результат: {_verdict(matches)}.**",
        "",
        "## Бінарники",
        "",
        "| | Реліз (expected) | Еталонна збірка (actual) |",
        "|---|---|---|",
        f"| Походження | `{context['release_asset']}` | образ `{context['image_id']}` |",
        f"| SHA-256 | `{context['release_sha256']}` | `{context['reference_sha256']}` |",
        f"| Коміт із `--version` | `{context['release_commit']}` | `{context['reference_commit']}` |",
        "| Backends | CPU і CUDA (запуск із `--task-type CPU`) | лише CPU |",
        "",
        "## Правило порівняння",
        "",
        f"- З відносним допуском `|a − b| ≤ {RELATIVE_TOLERANCE:g} · max(|a|, |b|)`: "
        f"{', '.join(f'`{key}`' for key in sorted(TOLERANT_MODEL_KEYS))} у моделі та колонки прогнозів "
        f"{', '.join(f'`{name}`' for name in sorted(TOLERANT_COLUMNS))}.",
        "- Решта полів моделі JSON (borders, спліти, кількість і форма дерев, CTR-таблиці, bias, параметри, "
        "метрики навчання) та решта колонок (зокрема `Class`) порівнюються точно.",
        "- NaN та ±Inf мають збігатися за видом.",
        f"- Виключені мінливі поля: {', '.join(f'`{field}`' for field in EXCLUDED_MODEL_FIELDS)}.",
        f"- Точність порівняння прогнозів: `calc` друкує щонайбільше {max(case['digits'] for case in cases)} "
        "значущих цифр, тому прогнози порівняні з цією точністю; значення листків і ваги в JSON "
        "порівняні з повною точністю запису моделі.",
        "",
        "## Результати",
        "",
        "| Набір | Дерев (реліз / збірка) | Значень моделі | Значень прогнозів | "
        "Найбільша відносна різниця (модель / прогнози) | Розбіжностей | Результат |",
        "|---|---|---|---|---|---|---|",
    ]
    for case in cases:
        model, predictions = case["model"], case["predictions"]
        lines.append(
            f"| {case['name']} | {case['trees'][0]} / {case['trees'][1]} | {model.values} | "
            f"{predictions.values} ({case['rows']} рядків) | {model.max_relative_difference:.3g} / "
            f"{predictions.max_relative_difference:.3g} | {model.divergences + predictions.divergences} | "
            f"{_verdict(_matches(case))} |")

    diverged = [case for case in cases if not _matches(case)]
    if diverged:
        lines += ["", "## Перша розбіжність по кожному набору"]
        for case in diverged:
            for kind in ("model", "predictions"):
                first = case[kind].first_divergence
                if first:
                    lines += ["", f"- {case['name']}, {kind}: `{first['location']}`: "
                                  f"expected `{first['expected']!r}`, actual `{first['actual']!r}`"]

    lines += ["", "## Команди та входи", "",
              "Обидва бінарники запускаються в контейнері еталонного образу з однаковими аргументами, "
              "кожен у власному порожньому каталозі. Набори лежать у `catboost/pytest/data` коду в образі."]
    for case in cases:
        lines += ["", f"### {case['name']}", "", "```sh",
                  f"catboost {shlex.join(case['fit'])}",
                  f"catboost {shlex.join(case['calc'])}",
                  "```", "",
                  "| Файл | SHA-256 |", "|---|---|"]
        lines += [f"| `{case['case']['dataset']}/{name}` | `{digest}` |" for name, digest in case["files"].items()]
    return "\n".join(lines) + "\n"


def _commit(binary):
    version = _run([binary, "--version"], None)
    for line in version.splitlines():
        if line.strip().startswith("Commit:"):
            return line.split(":", 1)[1].strip()
    raise RunError(f"{binary} --version reports no commit")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--release", required=True, help="official release CLI")
    parser.add_argument("--reference", required=True, help="CLI of the reference build")
    parser.add_argument("--data", required=True, help="upstream catboost/pytest/data")
    parser.add_argument("--work", required=True, help="empty directory for models and predictions")
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--result", required=True)
    args = parser.parse_args(argv)

    specification = json.loads(_read(args.cases))
    release = specification["release"]
    try:
        release_sha256 = _sha256(args.release)
        if release_sha256 != release["sha256"]:
            raise RunError(f"release asset SHA-256 mismatch: expected {release['sha256']}, actual {release_sha256}")
        binaries = {"release": args.release, "reference": args.reference}
        context = {
            "release_asset": release["asset"],
            "release_sha256": release_sha256,
            "reference_sha256": _sha256(args.reference),
            "release_commit": _commit(args.release),
            "reference_commit": _commit(args.reference),
            "image_id": args.image_id,
        }
        cases = [run_case(case, specification["fit_arguments"], binaries, args.data, args.work)
                 for case in specification["cases"]]
    except (RunError, OSError, ValueError) as error:
        print(f"compare: {error}", file=sys.stderr)
        return 2

    matches = all(_matches(case) for case in cases)
    with open(args.report, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(render_report(context, cases))
    with open(args.result, "w", encoding="utf-8", newline="\n") as stream:
        json.dump({
            "release_asset": release["asset"],
            "release_asset_sha256": release_sha256,
            "result": "match" if matches else "mismatch",
            "compared_image_id": args.image_id,
            "report": "reference/compare/report.md",
            "cases": len(cases),
            "values_compared": sum(case["model"].values + case["predictions"].values for case in cases),
            "max_relative_difference": max(max(case["model"].max_relative_difference,
                                               case["predictions"].max_relative_difference) for case in cases),
        }, stream, indent=2)

    for case in cases:
        print(f"{case['name']}: {'match' if _matches(case) else 'MISMATCH'}")
        for kind in ("model", "predictions"):
            first = case[kind].first_divergence
            if first:
                print(f"  first {kind} divergence at {first['location']}: expected {first['expected']!r}, "
                      f"actual {first['actual']!r}", file=sys.stderr)
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())
