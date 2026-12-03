#!/usr/bin/env python3
"""Fails when registry/upstream-features.json or registry/feature-exclusions.json is incomplete.

Contract: tests/TestSpecs/GATE-FEATREG-001.md; format, lists and commands: registry/README.md.
The upstream items are enumerated here by other means than in the generator
registry/inventory_upstream_features.py (Python is read with tokenize instead of ast, C++ with
whole-file regular expressions instead of a bracket scanner), and this script does not import it.
Python 3.12 standard library only.

Exit codes: 0 complete, 1 violations (one per line), 2 cannot check (error: ...).
"""

import argparse
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_CANNOT_CHECK = 2

SHA = "b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"
IMAGE = "catboost-reference:v1.2.10"
IMAGE_SOURCE = "/opt/catboost-reference/src"
REGISTRY = "registry/upstream-features.json"
EXCLUSIONS = "registry/feature-exclusions.json"
TESTS = "registry/upstream-tests.json"

REQUIRED = ("id", "kind", "scope", "name", "key", "aliases", "source", "csharp_counterpart",
            "platform", "upstream_tests", "tests", "status", "acceptance_criterion",
            "not_feature_reason", "notes")
EXCLUSION_REQUIRED = ("name", "binding", "source", "reason", "status", "approval")
STATUSES = ("not-ported", "ported", "not-a-feature")
FEATURE_KINDS = ("feature", "operation")
LINK_STATUSES = ("candidate-unverified", "verified", "none-found")
ID_PATTERN = re.compile(r"[A-Z][A-Z0-9]*-[A-Z][A-Z0-9]*-[0-9]{3}")
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
RISK_KEY = "parameter:training:per_object_feature_penalties"
BINDINGS = ("r", "spark", "jvm")
LISTS = ("feature:python", "feature:docs", "parameter:training", "parameter:cli",
         "parameter:metric", "parameter:python", "format:model", "format:column", "algorithm",
         "platform:cmake", "operation:c-api-model", "operation:c-api-train", "operation:cpp-api",
         "operation:cli", "feature:export", "feature:metric-class", "parameter:loss",
         "parameter:method", "format:dataset", "format:pairs", "format:baseline", "format:file",
         "exclusion:r", "exclusion:spark", "exclusion:jvm")

OPTIONS = "catboost/private/libs/options/"
PYTHON_ROOT = "catboost/python-package/"
CORE = PYTHON_ROOT + "catboost/core.py"


class CannotCheck(Exception):
    pass


# ---- reading the sources -----------------------------------------------------------------------

_COMMENTS = re.compile(r"""//[^\n]*|/\*.*?\*/|("(?:\\.|[^"\\\n])*")|((?<![0-9A-Za-z])'(?:\\.|[^'\\\n])*')""",
                       re.S)


def blank_comments(text: str) -> str:
    def keep(match):
        return match.group(0) if match.group(1) or match.group(2) else "\n" * match.group(0).count("\n")
    return _COMMENTS.sub(keep, text)


def read(source: Path, relative: str) -> str:
    path = source / relative
    try:
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    except OSError as error:
        raise CannotCheck(f"cannot read source file {relative}: {error}") from error


def code(source: Path, relative: str) -> str:
    return blank_comments(read(source, relative))


def walk(source: Path, directory: str, suffix: str) -> list:
    found = []
    for current, _, names in os.walk(source / directory):
        found.extend((Path(current) / n).relative_to(source).as_posix()
                     for n in names if n.endswith(suffix))
    return sorted(found)


def children(source: Path, directory: str, suffix: str) -> list:
    return [p for p in walk(source, directory, suffix) if p.rsplit("/", 1)[0] == directory]


def merge(found: dict, key: str, aliases=()) -> None:
    found.setdefault(key, set()).update(a for a in aliases if a != key.rsplit(":", 1)[-1])


# ---- Python, from tokens -----------------------------------------------------------------------

class Definition:
    def __init__(self, kind, name, owner):
        self.kind, self.name, self.owner = kind, name, owner
        self.bases, self.arguments = [], []


_SKIPPED = (tokenize.COMMENT, tokenize.NL)


def tokens_of(source: Path, relative: str) -> list:
    text = read(source, relative)
    try:
        return [t for t in tokenize.generate_tokens(io.StringIO(text).readline)
                if t.type not in _SKIPPED]
    except (tokenize.TokenError, SyntaxError) as error:
        raise CannotCheck(f"source file {relative} cannot be tokenized: {error}") from error


def header_parts(tokens: list, start: int) -> list:
    """Top-level comma separated token lists of the bracket group that opens at tokens[start]."""
    if start >= len(tokens) or tokens[start].string != "(":
        return []
    depth, parts, current = 0, [], []
    for token in tokens[start:]:
        if token.string in ("(", "[", "{"):
            depth += 1
            if depth == 1:
                continue
        elif token.string in (")", "]", "}"):
            depth -= 1
            if depth == 0:
                break
        if depth == 1 and token.string == ",":
            parts.append(current)
            current = []
        else:
            current.append(token)
    parts.append(current)
    return [p for p in parts if p]


def definitions(tokens: list) -> list:
    """Module-level classes and functions and the direct methods of those classes."""
    found, level, owner = [], 0, None
    for index, token in enumerate(tokens):
        if token.type == tokenize.INDENT:
            level += 1
        elif token.type == tokenize.DEDENT:
            level -= 1
        elif token.type == tokenize.NAME and token.string in ("class", "def"):
            name = tokens[index + 1].string
            if level == 0:
                owner = name if token.string == "class" else None
            elif not (level == 1 and owner and token.string == "def"):
                continue
            # a module-level `if` or `try` also indents; its body has no owner class
            item = Definition(token.string, name, owner if level == 1 else None)
            parts = header_parts(tokens, index + 2)
            if item.kind == "class":
                item.bases = [p[0].string for p in parts if len(p) == 1]
            else:
                item.arguments = [p[0].string for p in parts if p[0].type == tokenize.NAME
                                  and p[0].string not in ("self", "cls")]
            found.append(item)
        elif level == 0 and token.type == tokenize.NAME and token.start[1] == 0 \
                and token.string in ("if", "try", "with", "for", "while", "else", "except", "finally"):
            owner = None
    return found


def public_modules(source: Path) -> list:
    """[(dotted module name, path)]"""
    modules = []
    for relative in walk(source, PYTHON_ROOT + "catboost", ".py"):
        parts = relative[len(PYTHON_ROOT):-3].split("/")
        if not any(p.startswith("_") and p != "__init__" for p in parts):
            modules.append((".".join(parts), relative))
    return modules


def python_features(source: Path) -> tuple:
    """({key: aliases}, argument names of the functions that are features or public __init__)"""
    found, arguments = {}, []
    for module, relative in public_modules(source):
        prefix = f"feature:python:{module}."
        items = definitions(tokens_of(source, relative))
        classes = {d.name: d for d in items if d.kind == "class"}
        wanted = {n for n in classes if not n.startswith("_")}
        while True:
            more = {b for n in wanted for b in classes[n].bases
                    if b in classes and b.startswith("_")} - wanted
            if not more:
                break
            wanted |= more
        for item in items:
            public = not item.name.startswith("_")
            if item.owner is None and public:
                merge(found, prefix + item.name)
            elif item.owner in wanted and public:
                merge(found, f"{prefix}{item.owner}.{item.name}")
            elif not (item.name == "__init__" and item.owner in wanted
                      and not item.owner.startswith("_")):
                continue
            if item.kind == "def":
                arguments.extend((a, relative) for a in item.arguments)
    return found, arguments


def flat_tokens(tokens: list) -> str:
    return " ".join(t.string for t in tokens if t.type in (tokenize.NAME, tokenize.OP, tokenize.STRING))


def exported_names(source: Path, relative: str) -> list:
    """Names that the package __init__ imports, assigns at module level or lists in __all__."""
    text = re.sub(r"(?m)#[^\n]*$", "", read(source, relative))
    names = []
    for group, line in re.findall(r"(?m)^[ \t]*(?:from[ \t]+[\w.]+[ \t]+)?import[ \t]+(?:\(([^)]*)\)|([^\n(]+))",
                                  text):
        for part in (group or line).split(","):
            words = part.split()
            if words:
                names.append(words[-1].split(".")[0])
    names += re.findall(r"(?m)^(\w+)[ \t]*=(?!=)", text)
    for body in re.findall(r"__all__(?:[ \t]*=[ \t]*|\.extend\()\[([^\]]*)\]", text):
        names += re.findall(r"['\"](\w+)['\"]", body)
    return [n for n in dict.fromkeys(names) if not n.startswith("_")]


def python_exports(source: Path) -> tuple:
    """({key: aliases}, argument names of the compiled classes' methods)"""
    init = PYTHON_ROOT + "catboost/__init__.py"
    pyx = PYTHON_ROOT + "catboost/_catboost.pyx"
    modules = public_modules(source)
    parsed = {relative: definitions(tokens_of(source, relative)) for _, relative in modules}
    defined = {d.name for items in parsed.values() for d in items if d.owner is None}
    compiled = definitions(tokens_of(source, pyx))
    classes = {d.name for d in compiled if d.kind == "class"}
    found, arguments = {}, []
    for name in exported_names(source, init):
        if name in defined:
            continue
        merge(found, f"feature:python:catboost.{name}")
        for item in compiled:
            if name not in classes or item.owner != name or item.kind != "def":
                continue
            if not item.name.startswith("_"):
                merge(found, f"feature:python:catboost.{name}.{item.name}")
            if not item.name.startswith("_") or item.name == "__init__":
                arguments.extend((a, pyx) for a in item.arguments)
    for module, relative in modules:
        for name in re.findall(r"(?m)^(\w+)[ \t]*=[ \t]*_catboost\.\w+[ \t]*(?:#[^\n]*)?$",
                               read(source, relative)):
            if not name.startswith("_"):
                merge(found, f"feature:python:{module}.{name}")
    return found, arguments


def argument_synonyms(source: Path) -> list:
    """[(canonical, alias)] of `C = A` and `C = not A` between arguments of a function."""
    found = []
    for _, relative in public_modules(source):
        tokens = tokens_of(source, relative)
        stack, level, pending = [], 0, None  # stack: (body level, argument names)
        for index, token in enumerate(tokens):
            if token.type == tokenize.INDENT:
                level += 1
            elif token.type == tokenize.DEDENT:
                level -= 1
                while stack and level < stack[-1][0]:
                    stack.pop()
            elif token.type == tokenize.NAME and token.string == "def":
                parts = header_parts(tokens, index + 2)
                pending = {p[0].string for p in parts if p[0].type == tokenize.NAME} - {"self", "cls"}
                stack.append((level + 1, pending))
            elif stack and token.type == tokenize.NAME and index and (
                    tokens[index - 1].type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
                    or tokens[index - 1].string in (":", ";")):
                rest = []
                for following in tokens[index + 1:index + 5]:
                    if following.type in (tokenize.NEWLINE, tokenize.ENDMARKER) or following.string == ";":
                        break
                    rest.append(following.string)
                if rest[:1] != ["="] or len(rest) not in (2, 3) or (len(rest) == 3 and rest[1] != "not"):
                    continue
                canonical, alias = token.string, rest[-1]
                if canonical != alias and any({canonical, alias} <= names for _, names in stack):
                    found.append((canonical, alias, relative))
    return found


def python_parameters(source: Path, signatures: list) -> tuple:
    """(items of core.py, items of all methods)"""
    tokens = tokens_of(source, CORE)
    estimators = ("CatBoost", "CatBoostClassifier", "CatBoostRegressor", "CatBoostRanker")
    names = []
    for item in definitions(tokens):
        if item.kind == "def" and ((item.owner is None and item.name in ("train", "cv"))
                                   or (item.owner in estimators and item.name == "__init__")):
            names.extend(item.arguments)
    flat = flat_tokens(tokens)
    groups = {}
    for match in re.finditer(r"_process_synonyms_group \( \[ ([^\]]*) \]", flat):
        group = re.findall(r"['\"]([^'\"]*)['\"]", match.group(1))
        if group:
            groups.setdefault(group[0], []).extend(group[1:])
    for match in re.finditer(r"(?<!\. )\bparams \[ (['\"])(\w+)\1 \] = params \[ (['\"])(\w+)\3 \]", flat):
        if match.group(2) != match.group(4):
            groups.setdefault(match.group(2), []).append(match.group(4))
    resolved = argument_synonyms(source)
    synonyms = {name: set(found) for name, found in groups.items()}
    for canonical, alias, _ in resolved:
        synonyms.setdefault(canonical, set()).add(alias)
    aliases = {a for group in synonyms.values() for a in group}

    def items(candidates) -> dict:
        found = {}
        for name in candidates:
            if name not in aliases:
                merge(found, f"parameter:python:{name}", synonyms.get(name, ()))
        return found

    return (items((*names, *groups)),
            items((*(name for name, _ in signatures), *(c for c, _, _ in resolved))))


# ---- C++ and other files, by regular expressions -----------------------------------------------

def training_parameters(source: Path) -> dict:
    found = {}
    helper = code(source, OPTIONS + "plain_options_helper.cpp")
    names = re.findall(r"\bCopy\w*\s*\(\s*plainOptions\s*,[^\";]*\"([^\"]*)\"", helper)
    names += re.findall(r"\bplainOptions(?:\.Has\(|\[)\s*\"([^\"]*)\"", helper)
    for file in ("text_processing_options.cpp", "embedding_processing_options.cpp"):
        names += re.findall(r"\bconst\s+TString\s+\w+OptionName\s*=\s*\"([^\"]*)\"",
                            code(source, OPTIONS + file))
    for name in names:
        merge(found, f"parameter:training:{name}")
    return found


def cli_parameters(source: Path) -> dict:
    found = {}
    token = re.compile(r"\bAdd(LongOption|CharOption|LongName)\s*\(\s*(?:'(.)'\s*,?\s*)?(?:\"([^\"]*)\")?")
    files = walk(source, "catboost/app", ".cpp") + walk(source, "catboost/private/libs", ".cpp")
    for relative in files:
        if "ut" in relative.split("/")[:-1]:
            continue
        chains = []
        for call, short, literal in (m.groups() for m in token.finditer(code(source, relative))):
            if call != "LongName":
                aliases = [f"-{short}"] if short else []
                chains.append([literal if call == "LongOption" else None, aliases])
            elif literal and chains:
                if chains[-1][0] is None:
                    chains[-1][0] = literal
                else:
                    chains[-1][1].append(literal)
        for name, aliases in chains:
            if name:
                merge(found, f"parameter:cli:{name}", aliases)
    return found


def metric_parameters(source: Path) -> dict:
    found = {}
    border = re.search(r"PREDICTION_BORDER_PARAM\s*\[\]\s*=\s*\"([^\"]*)\"",
                       code(source, OPTIONS + "metric_options.h"))
    owners = re.compile(r"(?m)^\S[^\n=;(]*?\b(\w+)::(?:Create|ValidParamSets)\(|\bcase\s+ELossFunction::(\w+)")
    uses = (
        (r"\bValidParams->insert\(\s*\"([^\"]*)\"", None),
        (r"\bTParamInfo\s*\{\s*\"([^\"]*)\"", None),
        (r"\bValidParams->insert\(\s*GetCombination(Loss)Key\(", str.lower),
        (r"\bValidParams->insert\(\s*GetCombination(Weight)Key\(", str.lower),
    )
    for relative in children(source, "catboost/libs/metrics", ".cpp"):
        text = code(source, relative)
        starts = [(m.start(), m.group(1) or m.group(2)) for m in owners.finditer(text)]
        for pattern, convert in uses:
            for match in re.finditer(pattern, text):
                before = [name for position, name in starts if position < match.start()]
                if not before:
                    raise CannotCheck(f"{relative}: a metric parameter has no owner")
                value = convert(match.group(1)) if convert else match.group(1)
                merge(found, f"parameter:metric:{before[-1]}.{value}")
        for value in re.findall(r"\bvalidParams\.insert\(\s*\"([^\"]*)\"", text):
            merge(found, f"parameter:metric:common.{value}")
        if re.search(r"\bvalidParams\.insert\(\s*[\w:]*PREDICTION_BORDER_PARAM", text):
            value = border.group(1) if border else "PREDICTION_BORDER_PARAM"
            merge(found, f"parameter:metric:common.{value}")
    return found


def enums_of(source: Path, relative: str) -> list:
    """[(enum, [enumerators])]"""
    result = []
    for name, body in re.findall(r"\benum\b(?:\s+(?:class|struct))?\s+(\w+)[^{;()]*\{([^{}]*)\}",
                                 code(source, relative)):
        members = [re.match(r"\s*([A-Za-z_]\w*)?", part).group(1) for part in body.split(",")]
        result.append((name, [m for m in members if m]))
    return result


def formats(source: Path, relative: str, enum: str, scope: str) -> dict:
    found = {}
    raw = read(source, relative)
    for name, members in enums_of(source, relative):
        if name != enum:
            continue
        for member in members:
            comment = re.search(rf"(?m)^[ \t]*{member}\b[^\n]*?/\*([^\n]*?)\*/", raw) \
                if scope == "model" else None
            aliases = re.findall(r"\"([^\"]*)\"", comment.group(1)) if comment else []
            merge(found, f"format:{scope}:{member}", aliases)
    return found


def algorithms(source: Path) -> dict:
    found = {}
    for name, members in enums_of(source, OPTIONS + "enums.h"):
        for member in members:
            merge(found, f"algorithm:{name}:{member}")
    return found


def platforms(source: Path) -> dict:
    found = {}
    for relative in walk(source, "catboost", ".txt"):
        match = re.search(r"(?:^|/)CMakeLists\.([^/]+)\.txt$", relative)
        if match:
            merge(found, f"platform:cmake:{match.group(1)}")
    return found


def c_api(source: Path, relative: str, scope: str) -> dict:
    found = {}
    text = re.sub(r"(?m)^[ \t]*#[^\n]*", "", code(source, relative))
    for statement in text.split("CATBOOST_API")[1:]:
        match = re.match(r"[^;({]*?(\w+)\s*\(", statement)
        if match:
            merge(found, f"operation:{scope}:{match.group(1)}")
    return found


def cpp_api(source: Path) -> dict:
    """Members of ModelCalcerWrapper are the lines indented by exactly one level."""
    found = {}
    text = code(source, "catboost/libs/model_interface/wrapped_calcer.h")
    body = re.search(r"(?ms)^class\s+ModelCalcerWrapper\b.*?^\};", text)
    public = False
    for line in body.group(0).splitlines() if body else ():
        label = re.match(r"(public|private|protected)\s*:", line)
        if label:
            public = label.group(1) == "public"
            continue
        match = re.match(r" {4}(?! |using\b|typedef\b|friend\b)[^(=]*?(~?\b\w+)\s*\(", line)
        if public and match and match.group(1).lstrip("~") != "ModelCalcerWrapper":
            merge(found, f"operation:cpp-api:{match.group(1)}")
    return found


def cli_operations(source: Path) -> dict:
    found = {}
    for relative in children(source, "catboost/app", ".cpp"):
        match = re.search(r"/(?:(main)|mode_(\w+))\.cpp$", relative)
        if not match:
            continue
        prefix = "" if match.group(1) else match.group(2).replace("_", "-") + "."
        for name in re.findall(r"\bAddMode\(\s*\"([^\"]*)\"", code(source, relative)):
            merge(found, f"operation:cli:{prefix}{name}")
    return found


def library_files(source: Path, *suffixes: str) -> list:
    return [relative for directory in ("catboost/libs", "catboost/private/libs")
            for suffix in suffixes for relative in walk(source, directory, suffix)]


def loss_parameters(source: Path) -> dict:
    found = {}
    call = r"\bGet(?:Loss)?Params(?:Map)\(\)"
    literal = r"\s*\(\s*\"([^\"]*)\""
    for relative in library_files(source, ".cpp", ".h"):
        if "ut" in relative.split("/")[:-1]:
            continue
        text = code(source, relative)
        names = re.findall(r"\bGetParamOrDefault\s*\(\s*(?:[\w:.>-]|\(\))+\s*,\s*\"([^\"]*)\"", text)
        names += re.findall(call + r"\s*\.\s*(?:find|contains|at)" + literal, text)
        variables = {"lossParams", "metricParams"}
        for statement in re.split(r"[;{}]", text):
            declared = re.search(rf"(\w+)\s*=[^=]*{call}\s*$", statement)
            if declared:
                variables.add(declared.group(1))
        variables.update(re.findall(rf"(\w+)\(\s*(?:\w+(?:\.|->))*{call[2:]}\s*\)", text))
        for variable, name in re.findall(r"(?<![\w.>])(\w+)\s*\.\s*(?:find|contains|at)" + literal, text):
            if variable in variables:
                names.append(name)
        for name in names:
            merge(found, f"parameter:metric:loss.{name}")
    return found


def metric_classes(source: Path) -> dict:
    """catboost.metrics.<Metric><suffix> for every exported metric."""
    text = "\n".join(code(source, f) for f in children(source, "catboost/libs/metrics", ".cpp"))
    functions = {}
    for name, body in re.findall(r"(?ms)^(?:static )?(?:TVector<TParamSet>|bool) ([\w:]+)\([^()\n]*\) \{(.*?)^\}",
                                 text):
        functions[name] = body
    if "ValidParamSets" not in functions:
        return {}

    def branches(body: str) -> list:
        """[(labels, returned expression)]"""
        parts = re.split(r"\breturn\b([^;]*);", body)
        return [(re.findall(r"case\s+ELossFunction::(\w+)|(default)\s*:", labels), value.strip())
                for labels, value in zip(parts[::2], parts[1::2])]

    skipped = {case for labels, value in branches(functions.get("IsSkipInMetricsParamsExport", ""))
               if value == "true" for case, _ in labels}
    owners, queue = {}, ["ValidParamSets"]
    while queue:
        for labels, value in branches(functions.get(queue.pop(0), "")):
            for case, default in labels:
                if case:
                    owners.setdefault(case, value)
                elif default and value.endswith("(metric)"):
                    queue.append(value.split("(")[0])
    found = {}
    losses = [m for name, members in enums_of(source, OPTIONS + "enums.h") if name == "ELossFunction"
              for m in members]
    for loss in losses:
        value = owners.get(loss, "")
        if loss in skipped or value == "{}":
            continue
        body = functions.get(value.removesuffix("()"))
        if body is None:
            raise CannotCheck(f"source: no parameter sets found for the metric {loss}")
        for suffix in re.findall(r"\}\s*,\s*\"([^\"]*)\"\s*\}", body):
            merge(found, f"feature:python:catboost.metrics.{loss}{suffix}")
    return found


def data_formats(source: Path, scope: str, factory: str) -> dict:
    found = {}
    token = re.compile(factory + r"::TRegistrator<.*?>\s+\w+\(\s*\"([^\"\n]+)\"", re.S)
    for relative in library_files(source, ".cpp"):
        for statement in code(source, relative).split(";"):
            for name in token.findall(statement):
                merge(found, f"format:{scope}:{name}")
    return found


# ---- binding-only parameters -------------------------------------------------------------------

def r_arguments(text: str) -> list:
    """Argument names of the functions assigned at the start of a line."""
    text = re.sub(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|#[^\n]*""",
                  lambda m: '""' if m.group(1) else "", text)
    names = []
    for match in re.finditer(r"(?m)^[\w.$]+[ \t]*<-[ \t]*function[ \t]*\(", text):
        depth, current = 1, ""
        for char in text[match.end():]:
            depth += (char in "([{") - (char in ")]}")
            if depth == 0:
                break
            if depth == 1 and char not in ")]}":
                current += char
        names += [p.split("=")[0].strip() for p in current.split(",")]
    return [n for n in names if n and n != "..."]


def r_parameters(source: Path) -> list:
    found = []
    for relative in children(source, "catboost/R-package/R", ".R"):
        text = read(source, relative)
        for names in re.findall(r"(?m)^#'[ \t]*@param[ \t]+([\w.]+(?:[ \t]*,[ \t]*[\w.]+)*)", text):
            found.extend((name.strip(), relative) for name in names.split(","))
        found.extend((name, relative) for name in re.findall(
            r"(?m)^#'[ \t]*\\item[ \t]+([A-Za-z_.][\w.]*)[ \t]*$", text))
        found.extend((name, relative) for name in r_arguments(text))
    return found


def spark_parameters(source: Path) -> list:
    found = []
    for relative in walk(source, "catboost/spark", ".scala"):
        if "/src/main/" in relative and relative.rsplit("/", 2)[-2] == "params":
            found.extend((name, relative) for name in re.findall(
                r"\bfinal\s+val\s+(\w+)\s*:\s*[\w.]*Param\b", code(source, relative)))
    return found


def jvm_parameters(source: Path) -> list:
    found = []
    signature = re.compile(r"\bpublic\s+(?:[\w.<>\[\],?@]+\s+)*?\w+\s*\(([^()]*)\)\s*(?:throws[^{;]*)?[{;]")
    for relative in walk(source, "catboost/jvm-packages", ".java"):
        if "/src/main/java/" not in relative:
            continue
        for arguments in signature.findall(code(source, relative)):
            flat = arguments
            while re.search(r"<[^<>]*>", flat):
                flat = re.sub(r"<[^<>]*>", "", flat)
            for argument in flat.split(","):
                name = re.search(r"(\w+)\s*(?:\[\s*\]\s*)*$", argument)
                if name:
                    found.append((name.group(1), relative))
    return found


# ---- enumeration -------------------------------------------------------------------------------

def enumerate_source(source: Path) -> tuple:
    """({list: {key: aliases}}, {binding: {name: [paths]}})"""
    docs = {}
    for page in children(source, "catboost/docs/en/concepts", ".md"):
        merge(docs, "feature:docs:" + page.rsplit("/", 1)[-1][:-3])
    features, arguments = python_features(source)
    exports, compiled = python_exports(source)
    core_parameters, method_parameters = python_parameters(source, arguments + compiled)
    file_formats = {}
    for kind in ("input", "output"):
        for page in children(source, "catboost/docs/en/concepts", ".md"):
            stem = page.rsplit("/", 1)[-1][:-3]
            if stem.startswith(f"{kind}-data_"):
                merge(file_formats, f"format:file:{stem}")
    lists = {
        "feature:python": features,
        "feature:export": exports,
        "feature:metric-class": metric_classes(source),
        "parameter:loss": loss_parameters(source),
        "parameter:method": method_parameters,
        "format:dataset": data_formats(source, "dataset", "TDatasetLoaderFactory"),
        "format:pairs": data_formats(source, "pairs", "TPairsDataLoaderFactory"),
        "format:baseline": data_formats(source, "baseline", "TBaselineReaderFactory"),
        "format:file": file_formats,
        "feature:docs": docs,
        "parameter:training": training_parameters(source),
        "parameter:cli": cli_parameters(source),
        "parameter:metric": metric_parameters(source),
        "parameter:python": core_parameters,
        "format:model": formats(source, "catboost/libs/model/enums.h", "EModelType", "model"),
        "format:column": formats(source, "catboost/libs/column_description/column.h", "EColumn",
                                 "column"),
        "algorithm": algorithms(source),
        "platform:cmake": platforms(source),
        "operation:c-api-model": c_api(source, "catboost/libs/model_interface/c_api.h", "c-api-model"),
        "operation:c-api-train": c_api(source, "catboost/libs/train_interface/catboost_api.h",
                                       "c-api-train"),
        "operation:cpp-api": cpp_api(source),
        "operation:cli": cli_operations(source),
    }
    bindings = {}
    for binding, found in (("r", r_parameters(source)), ("spark", spark_parameters(source)),
                           ("jvm", jvm_parameters(source))):
        names = {}
        for name, path in found:
            names.setdefault(name, set()).add(path)
        bindings[binding] = names
    empty = [name for name in LISTS
             if not (bindings[name.split(":")[1]] if name.startswith("exclusion:") else lists[name])]
    if empty:
        raise CannotCheck(f"no items found in the source for: {', '.join(empty)}")
    return lists, bindings


def normalized(name: str) -> str:
    return re.sub(r"[_\-.]", "", name).lower()


def binding_only(lists: dict, bindings: dict) -> set:
    """{(binding, name)} that the core, the CLI and the Python package do not have."""
    core = set()
    for items in lists.values():
        for key, aliases in items.items():
            kind, scope, name = key.split(":", 2)
            if kind not in ("parameter", "algorithm", "format"):
                continue
            # an algorithm key is algorithm:<Enum>:<name>, so the third part is the name
            core.add(normalized(name))
            if scope == "metric":
                core.add(normalized(name.rsplit(".", 1)[-1]))
            core.update(normalized(a) for a in aliases if not a.startswith("-"))
    return {(binding, name) for binding, names in bindings.items() for name in names
            if normalized(name) not in core}


# ---- registries --------------------------------------------------------------------------------

def load(root: Path, relative: str) -> dict:
    name = Path(relative).name
    try:
        value = json.loads((root / relative).read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise CannotCheck(f"{name} cannot be read: {error}") from error
    except ValueError as error:
        raise CannotCheck(f"{name} is not valid JSON: {error}") from error
    if not isinstance(value, dict) or not isinstance(value.get("entries"), list) \
            or not all(isinstance(e, dict) for e in value["entries"]):
        raise CannotCheck(f"{name} does not match the expected format: no 'entries' list of objects")
    if value.get("schema_version") != 1:
        raise CannotCheck(f"{name} has an unsupported schema_version")
    if value.get("source_sha") != SHA:
        raise CannotCheck(f"{name} source_sha is not the pinned sha {SHA}")
    return value


def text_value(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def good_source(value, source: Path) -> bool:
    if not isinstance(value, dict) or value.get("sha") != SHA or not text_value(value.get("path")):
        return False
    path = value["path"]
    return "\\" not in path and ".." not in path.split("/") and not path.startswith("/") \
        and (source / path).is_file()


def token(value, fallback: str) -> str:
    return value if isinstance(value, str) and value and not re.search(r"\s", value) else fallback


def text_list(value) -> bool:
    return isinstance(value, list) and all(text_value(item) for item in value)


def optional_text(value) -> bool:
    return value is None or isinstance(value, str)


VALUES = {
    "platform": text_value,
    "acceptance_criterion": text_value,
    "tests": text_list,
    "aliases": text_list,
    "csharp_counterpart": lambda value: value is None or text_value(value),
    "notes": optional_text,
    "not_feature_reason": optional_text,
}


def entry_violations(entry: dict, key: str, source: Path, test_ids: set, aliases) -> list:
    found = []

    def report(code_name, detail=None):
        found.append(f"violation: {code_name}: {key}" + (f" {detail}" if detail else ""))

    for field in REQUIRED:
        if field not in entry:
            report("missing-field", field)
    if "id" in entry and not (isinstance(entry["id"], str) and ID_PATTERN.fullmatch(entry["id"])):
        report("bad-id")
    if all(f in entry for f in ("key", "kind", "scope", "name")) \
            and entry["key"] != f"{entry['kind']}:{entry['scope']}:{entry['name']}":
        report("bad-key")
    if "source" in entry and not good_source(entry["source"], source):
        report("bad-source")
    wrong = [field for field, valid in VALUES.items() if field in entry and not valid(entry[field])]
    for field in wrong:
        report("bad-value", field)
    if "aliases" in entry and "aliases" not in wrong:
        listed = entry["aliases"]
        for alias in sorted(aliases):
            if alias not in listed:
                report("missing-alias", token(alias, "alias"))
    status = entry.get("status")
    if "status" in entry:
        if status not in STATUSES \
                or (status == "ported" and not text_value(entry.get("csharp_counterpart"))) \
                or (status == "not-a-feature" and entry.get("kind") not in FEATURE_KINDS):
            report("bad-status")
        elif status == "not-a-feature" and not text_value(entry.get("not_feature_reason")):
            report("reason-missing")
    if "upstream_tests" in entry:
        link = entry["upstream_tests"]
        link = link if isinstance(link, dict) else {}
        ids = link.get("ids")
        if link.get("status") not in LINK_STATUSES or not isinstance(ids, list) \
                or not all(isinstance(i, str) for i in ids) \
                or (link["status"] == "none-found") != (not ids):
            report("bad-tests")
        else:
            for test_id in ids:
                if test_id not in test_ids:
                    report("unknown-test", token(test_id, "id"))
    if key == RISK_KEY and "notes" in entry and "UsedFeaturesPerObject" not in str(entry["notes"]):
        report("missing-risk-note")
    return found


def check_registry(entries: list, expected: dict, source: Path, test_ids: set) -> list:
    violations, keys, ids = [], set(), set()
    for index, entry in enumerate(entries):
        key = token(entry.get("key"), f"entry#{index}")
        violations += entry_violations(entry, key, source, test_ids, expected.get(key, ()))
        if isinstance(entry.get("id"), str):
            if entry["id"] in ids:
                violations.append(f"violation: duplicate-id: {key}")
            ids.add(entry["id"])
        if isinstance(entry.get("key"), str):
            if key in keys:
                violations.append(f"violation: duplicate-id: {key}")
            elif key not in expected:
                violations.append(f"violation: stale-entry: {key}")
            keys.add(key)
    violations += [f"violation: missing-entry: {key}" for key in sorted(set(expected) - keys)]
    return violations


def approved(value) -> bool:
    if not isinstance(value, dict) or not text_value(value.get("by")):
        return False
    date = value.get("date")
    if not isinstance(date, str) or not DATE_PATTERN.fullmatch(date):
        return False
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        return False
    return True


def check_exclusions(entries: list, required: set, bindings: dict, source: Path) -> list:
    violations, seen = [], set()
    for index, entry in enumerate(entries):
        binding, name = entry.get("binding"), entry.get("name")
        key = token(f"exclusion:{binding}:{name}", f"exclusion#{index}")

        def report(code_name, detail=None):
            violations.append(f"violation: {code_name}: {key}" + (f" {detail}" if detail else ""))

        for field in EXCLUSION_REQUIRED:
            if field not in entry:
                report("missing-field", field)
        if isinstance(binding, str) and isinstance(name, str):
            if (binding, name) in seen:
                report("duplicate-id")
            elif (binding, name) not in required:
                report("stale-exclusion")
            seen.add((binding, name))
        if "source" in entry and not good_source(entry["source"], source):
            report("bad-source")
        if "reason" in entry and not text_value(entry["reason"]):
            report("reason-missing")
        if "status" in entry:
            if entry["status"] not in ("proposed", "approved"):
                report("bad-status")
            elif entry["status"] == "approved" and not approved(entry.get("approval")):
                report("exclusion-not-approved")
    violations += [f"violation: missing-exclusion: exclusion:{binding}:{name}"
                   for binding, name in sorted(required - seen) if binding in BINDINGS]
    return violations


def copy_from_image(target: Path) -> None:
    try:
        producer = subprocess.Popen(
            ["docker", "run", "--rm", IMAGE, "tar", "-C", IMAGE_SOURCE, "-cf", "-", "catboost"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        extractor = subprocess.run(["tar", "-C", str(target), "-xf", "-"], stdin=producer.stdout,
                                   capture_output=True, check=False)
        producer.stdout.close()
        errors = producer.stderr.read().decode(errors="replace")
        status = producer.wait()
    except OSError as error:
        raise CannotCheck(f"source is missing: cannot run docker for image {IMAGE}: {error}") from error
    if status != 0 or extractor.returncode != 0:
        raise CannotCheck(f"source is missing: cannot copy sources from image {IMAGE}: {errors.strip()}")


def check(root: Path, source: Path) -> list:
    registry = load(root, REGISTRY)["entries"]
    if not registry:
        raise CannotCheck(f"{Path(REGISTRY).name} has no entries")
    exclusions = load(root, EXCLUSIONS)["entries"]
    test_ids = {e.get("id") for e in load(root, TESTS)["entries"]}
    lists, bindings = enumerate_source(source)
    expected = {}
    for items in lists.values():
        for key, aliases in items.items():
            expected.setdefault(key, set()).update(aliases)
    return check_registry(registry, expected, source, test_ids) \
        + check_exclusions(exclusions, binding_only(lists, bindings), bindings, source)


def run(args) -> int:
    root = args.root.resolve()
    temp = None
    try:
        if args.source is not None:
            source = args.source
            if not source.is_dir():
                raise CannotCheck(f"source directory {source} does not exist")
        else:
            temp = tempfile.TemporaryDirectory()
            source = Path(temp.name)
            copy_from_image(source)
        violations = check(root, source)
        if violations:
            print("\n".join(violations), file=sys.stderr)
            return EXIT_VIOLATIONS
        print("check_upstream_features: ok")
        return EXIT_OK
    except CannotCheck as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CANNOT_CHECK
    finally:
        if temp is not None:
            temp.cleanup()


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2],
                        help="repository root; default: the repository of this script")
    parser.add_argument("--source", type=Path,
                        help="upstream root; default: copied from the reference image")
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
