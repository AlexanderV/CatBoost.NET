#!/usr/bin/env python3
"""Generates registry/upstream-features.json: features, parameters, formats, algorithms, platforms
and operations of the pinned upstream CatBoost sources.

Contract: tests/TestSpecs/GATE-FEATREG-001.md; format and commands: registry/README.md.
Without --source the sources are copied from the reference image. Manual fields of an existing
--out file are kept. Python 3.12 standard library only.

Exit codes: 0 written, 2 cannot generate (error: ...).
"""

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EXIT_OK = 0
EXIT_CANNOT_GENERATE = 2

SHA = "b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084"
IMAGE = "catboost-reference:v1.2.10"
IMAGE_SOURCE = "/opt/catboost-reference/src"
HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "upstream-features.json"
DEFAULT_TESTS = HERE / "upstream-tests.json"

OPTIONS = "catboost/private/libs/options/"
PYTHON_ROOT = "catboost/python-package/"
CORE = PYTHON_ROOT + "catboost/core.py"
MODEL_API = "catboost/libs/model_interface/"
MAX_CANDIDATES = 20
RISK_KEY = "parameter:training:per_object_feature_penalties"
RISK_NOTE = ("Unverified risk: the iteration dump and the step mode do not carry "
             "UsedFeaturesPerObject, so per-object feature penalties may not repeat from a dumped "
             "state. Check it and extend the dump before porting these penalties (LIM-001).")

ACCEPTANCE = {
    "feature": "The capability is available in C# and its behaviour matches the reference per AD-22.",
    "parameter": "The parameter and its aliases are accepted with the default, validation and "
                 "effect of the reference, matching per AD-22.",
    "format": "The format is read and written compatibly with the reference (INV-4, AD-22).",
    "algorithm": "The variant is implemented and matches the reference per AD-22.",
    "platform": "Build and conformance (AD-22) pass on the platform, or the product owner decides "
                "otherwise.",
    "operation": "A public .NET counterpart of the operation gives the results and error "
                 "conditions of the reference per AD-22.",
}

AREAS = {
    "feature:python": ("API", "PYAPI"),
    "feature:docs": ("API", "DOCPAGE"),
    "parameter:training": ("TRAINING", "PARAM"),
    "parameter:cli": ("CLI", "OPTION"),
    "parameter:python": ("API", "PYPARAM"),
    "format:model": ("MODEL", "FORMAT"),
    "format:column": ("DATA", "COLUMN"),
    "format:dataset": ("DATA", "DATASET"),
    "format:pairs": ("DATA", "PAIRS"),
    "format:baseline": ("DATA", "BASELINE"),
    "format:file": ("DATA", "FILE"),
    "platform:cmake": ("CORE", "PLATFORM"),
    "operation:c-api-model": ("INFERENCE", "CAPI"),
    "operation:c-api-train": ("TRAINING", "CAPI"),
    "operation:cpp-api": ("INFERENCE", "CPPAPI"),
    "operation:cli": ("CLI", "MODE"),
}


class CannotGenerate(Exception):
    pass


# ---- source reading ----------------------------------------------------------------------------

def strip_comments(text: str) -> str:
    """Blanks C-like comments (keeping line breaks); literals stay as they are."""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            while i < n and text[i] != "\n":
                i += 1
        elif two == "/*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append("\n" * text.count("\n", i, end))
            i = end
        elif c == '"' or (c == "'" and not (i > 0 and text[i - 1].isalnum())):
            j = i + 1
            while j < n and text[j] not in (c, "\n"):
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


class Source:
    def __init__(self, root: Path):
        self.root = root

    def text(self, relative: str) -> str:
        path = self.root / relative
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8", errors="replace")

    def code(self, relative: str) -> str:
        return strip_comments(self.text(relative))

    def files(self, directory: str, pattern: str) -> list:
        base = self.root / directory
        return sorted(p.relative_to(self.root).as_posix() for p in base.glob(pattern) if p.is_file())


class Items:
    """key -> (kind, scope, name, source path, aliases), merged over repeated occurrences."""

    def __init__(self):
        self.found = {}

    def add(self, kind: str, scope: str, name: str, path: str, aliases=()):
        key = f"{kind}:{scope}:{name}"
        item = self.found.setdefault(key, {"kind": kind, "scope": scope, "name": name,
                                           "path": path, "aliases": []})
        item["aliases"].extend(a for a in aliases if a != name and a not in item["aliases"])

    def merge(self, other: "Items"):
        for item in other.found.values():
            self.add(item["kind"], item["scope"], item["name"], item["path"], item["aliases"])


def scan_to(code: str, start: int, stop: str) -> int:
    """Index of the first char of `stop` at bracket depth 0 from start, skipping literals."""
    depth, i = 0, start
    while i < len(code):
        c = code[i]
        if c in "\"'" and not (c == "'" and code[i - 1].isalnum()):
            i += 1
            while i < len(code) and code[i] not in (c, "\n"):
                i += 2 if code[i] == "\\" else 1
        elif depth == 0 and c in stop:
            return i
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth < 0:
                return i
        i += 1
    return len(code)


# ---- Python ------------------------------------------------------------------------------------

def parse_python(source: Source, relative: str):
    try:
        return ast.parse(source.text(relative))
    except (SyntaxError, ValueError) as error:
        raise CannotGenerate(f"source file {relative} cannot be parsed: {error}") from error


def functions_of(body: list) -> list:
    return [n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def public_modules(source: Source) -> list:
    """[(dotted module name, path)] of the .py files without private path components."""
    modules = []
    for relative in source.files(PYTHON_ROOT + "catboost", "**/*.py"):
        parts = relative[len(PYTHON_ROOT):-3].split("/")
        if not any(p.startswith("_") and p != "__init__" for p in parts):
            modules.append((".".join(parts), relative))
    return modules


def python_features(source: Source, items: Items) -> list:
    """Adds the features defined in .py files; returns the functions whose arguments are
    parameters, as [(argument names, path)]."""
    signatures = []
    for module, relative in public_modules(source):
        tree = parse_python(source, relative)
        classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}

        def add(name, function=None):
            items.add("feature", "python", f"{module}.{name}", relative)
            if function:
                signatures.append((argument_names(function), relative))

        for function in functions_of(tree.body):
            if not function.name.startswith("_"):
                add(function.name, function)
        public = [c for c in classes.values() if not c.name.startswith("_")]
        owners = {c.name for c in public}
        queue = list(public)
        while queue:
            for base in queue.pop().bases:
                name = base.id if isinstance(base, ast.Name) else None
                if name in classes and name.startswith("_") and name not in owners:
                    owners.add(name)
                    queue.append(classes[name])
        for node in classes.values():
            if node.name not in owners:
                continue
            if not node.name.startswith("_"):
                add(node.name)
            for method in functions_of(node.body):
                if not method.name.startswith("_"):
                    add(f"{node.name}.{method.name}", method)
                elif method.name == "__init__" and not node.name.startswith("_"):
                    signatures.append((argument_names(method), relative))
    return signatures


def argument_names(function) -> list:
    arguments = function.args
    return [a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
            if a.arg not in ("self", "cls")]


def module_statements(body: list):
    """Statements of a module, including those inside its if and try blocks."""
    for node in body:
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for field in ("body", "orelse", "finalbody"):
            yield from module_statements(getattr(node, field, []))
        for handler in getattr(node, "handlers", []):
            yield from module_statements(handler.body)


def exported_names(tree) -> list:
    names = []
    for node in module_statements(tree.body):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names += [a.asname or a.name.partition(".")[0] for a in node.names]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names += [t.id for t in targets if isinstance(t, ast.Name)]
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
                names += literal_strings(node.value)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if isinstance(call.func, ast.Attribute) and call.func.attr == "extend" \
                    and isinstance(call.func.value, ast.Name) and call.func.value.id == "__all__" \
                    and call.args:
                names += literal_strings(call.args[0])
    return [n for n in names if not n.startswith("_") and n != "*"]


def python_comments_blanked(text: str) -> str:
    return re.sub(r"""("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|#[^\n]*""",
                  lambda m: m.group(1) or "", text)


def parameter_list(text: str, opening: int) -> list:
    """Top-level comma separated parts of the bracket group that starts at text[opening]."""
    position, parts = opening + 1, []
    while position < len(text):
        end = scan_to(text, position, ",")
        parts.append(text[position:end].strip())
        if text[end:end + 1] != ",":
            break
        position = end + 1
    return [p for p in parts if p]


def pyx_methods(code: str, name: str):
    """[(method, argument names)] of a class of a .pyx file, or None when there is no such class."""
    declared = re.search(rf"(?m)^(?:cdef[ \t]+)?class[ \t]+{name}\b[^\n]*$", code)
    if not declared:
        return None
    body = code[declared.end():]
    following = re.search(r"(?m)^(?:class|cdef|cpdef|ctypedef|def|include|from|import|cimport|if|IF"
                          r"|@|\w+[ \t]*=)", body)
    if following:
        body = body[:following.start()]
    methods = []
    for match in re.finditer(r"(?m)^    def[ \t]+(\w+)[ \t]*\(", body):
        arguments = []
        for part in parameter_list(body, match.end() - 1):
            words_before = re.findall(r"\w+", re.split(r"[=:]", part)[0])
            if not part.startswith("*") and words_before:
                arguments.append(words_before[-1])
        methods.append((match.group(1), [a for a in arguments if a not in ("self", "cls")]))
    return methods


def python_exports(source: Source, items: Items) -> list:
    """Public names without a .py definition; returns signatures of the compiled classes."""
    init = PYTHON_ROOT + "catboost/__init__.py"
    pyx = PYTHON_ROOT + "catboost/_catboost.pyx"
    modules = public_modules(source)
    trees = {relative: parse_python(source, relative) for _, relative in modules}
    defined = {n.name for tree in trees.values() for n in tree.body
               if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    compiled = python_comments_blanked(source.text(pyx))
    signatures = []
    for name in exported_names(trees[init]) if init in trees else ():
        if name in defined:
            continue
        items.add("feature", "python", f"catboost.{name}", init)
        for method, arguments in pyx_methods(compiled, name) or ():
            if not method.startswith("_"):
                items.add("feature", "python", f"catboost.{name}.{method}", pyx)
            if not method.startswith("_") or method == "__init__":
                signatures.append((arguments, pyx))
    for module, relative in modules:
        for node in trees[relative].body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Attribute) \
                    and isinstance(node.value.value, ast.Name) and node.value.value.id == "_catboost":
                for target in node.targets:
                    if isinstance(target, ast.Name) and not target.id.startswith("_"):
                        items.add("feature", "python", f"{module}.{target.id}", relative)
    return signatures


def literal_strings(node) -> list:
    if isinstance(node, (ast.List, ast.Tuple)):
        return [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []


def params_key(node):
    """'x' of the expression params['x'], else None."""
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) \
            and node.value.id == "params" and isinstance(node.slice, ast.Constant):
        return node.slice.value
    return None


def group_synonyms(tree) -> dict:
    """{canonical: [aliases]} of the synonym groups and params[...] assignments of core.py."""
    synonyms = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id == "_process_synonyms_group" and node.args:
            group = literal_strings(node.args[0])
            if group:
                synonyms.setdefault(group[0], []).extend(group[1:])
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            canonical, alias = params_key(node.targets[0]), params_key(node.value)
            if canonical and alias and canonical != alias:
                synonyms.setdefault(canonical, []).append(alias)
    return synonyms


def argument_synonyms(source: Source) -> list:
    """[(canonical, alias, path)] of `C = A` and `C = not A` between arguments of a function."""
    found = []
    for _, relative in public_modules(source):
        for function in ast.walk(parse_python(source, relative)):
            if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            arguments = set(argument_names(function))
            for node in ast.walk(function):
                if not (isinstance(node, ast.Assign) and len(node.targets) == 1):
                    continue
                target, value = node.targets[0], node.value
                if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not):
                    value = value.operand
                if isinstance(target, ast.Name) and isinstance(value, ast.Name) \
                        and target.id != value.id and {target.id, value.id} <= arguments:
                    found.append((target.id, value.id, relative))
    return found


def python_parameters(source: Source, core: Items, methods: Items, signatures: list) -> None:
    tree = parse_python(source, CORE)
    estimators = ("CatBoost", "CatBoostClassifier", "CatBoostRegressor", "CatBoostRanker")
    functions = [f for f in functions_of(tree.body) if f.name in ("train", "cv")]
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name in estimators:
            functions.extend(f for f in functions_of(node.body) if f.name == "__init__")
    groups = group_synonyms(tree)
    resolved = argument_synonyms(source)
    synonyms = {name: list(aliases) for name, aliases in groups.items()}
    for canonical, alias, _ in resolved:
        synonyms.setdefault(canonical, []).append(alias)
    aliases = {a for group in synonyms.values() for a in group}

    def add(items, name, path):
        if name not in aliases:
            items.add("parameter", "python", name, path, dict.fromkeys(synonyms.get(name, ())))

    for name in (*(a for f in functions for a in argument_names(f)), *groups):
        add(core, name, CORE)
    for arguments, path in signatures:
        for name in arguments:
            add(methods, name, path)
    for canonical, _, path in resolved:
        add(methods, canonical, path)


# ---- C++ and other files -----------------------------------------------------------------------

def training_parameters(source: Source, items: Items) -> None:
    helper = OPTIONS + "plain_options_helper.cpp"
    code = source.code(helper)
    for call in re.finditer(r"\bCopy\w*\s*\(", code):
        arguments = code[call.end():scan_to(code, call.end(), ")")]
        match = re.match(r"\s*plainOptions\s*,[^\"]*\"([^\"]*)\"", arguments)
        if match:
            items.add("parameter", "training", match.group(1), helper)
    for match in re.finditer(r"\bplainOptions(?:\.Has\(|\[)\s*\"([^\"]*)\"", code):
        items.add("parameter", "training", match.group(1), helper)
    for file in ("text_processing_options.cpp", "embedding_processing_options.cpp"):
        for match in re.finditer(r"\bconst\s+TString\s+\w+OptionName\s*=\s*\"([^\"]*)\"",
                                 source.code(OPTIONS + file)):
            items.add("parameter", "training", match.group(1), OPTIONS + file)


def cli_parameters(source: Source, items: Items) -> None:
    files = source.files("catboost/app", "**/*.cpp") + source.files("catboost/private/libs", "**/*.cpp")
    for relative in files:
        if "/ut/" in relative:
            continue
        code = source.code(relative)
        calls = list(re.finditer(r"\bAdd(Long|Char)Option\s*\(", code))
        for index, call in enumerate(calls):
            limit = calls[index + 1].start() if index + 1 < len(calls) else len(code)
            chain = code[call.end():min(limit, scan_to(code, call.start(), ";"))]
            head = re.match(r"\s*(?:'(.)'\s*(?:,\s*)?)?(?:\"([^\"]*)\")?", chain)
            short = head.group(1)
            long_names = re.findall(r"\bAddLongName\s*\(\s*\"([^\"]*)\"", chain)
            if call.group(1) == "Long":
                name = head.group(2)
            else:
                name = long_names[0] if long_names else None
            if name:
                aliases = long_names + ([f"-{short}"] if short else [])
                items.add("parameter", "cli", name, relative, aliases)


def border_parameter(source: Source) -> str:
    match = re.search(r"PREDICTION_BORDER_PARAM\s*\[\]\s*=\s*\"([^\"]*)\"",
                      source.code(OPTIONS + "metric_options.h"))
    return match.group(1) if match else "PREDICTION_BORDER_PARAM"


def metric_parameters(source: Source, items: Items) -> None:
    token = re.compile(
        r"^[A-Za-z][^\n=;(]*?\b(?P<definition>\w+)::(?:Create|ValidParamSets)\("
        r"|\bcase\s+ELossFunction::(?P<case>\w+)"
        r"|\bValidParams->insert\(\s*(?:\"(?P<value>[^\"]*)\"|GetCombination(?P<combo>Loss|Weight)Key\()"
        r"|\bTParamInfo\s*\{\s*\"(?P<info>[^\"]*)\""
        r"|\bvalidParams\.insert\(\s*(?:\"(?P<common>[^\"]*)\"|(?P<constant>[\w:]*PREDICTION_BORDER_PARAM))",
        re.MULTILINE)
    for relative in source.files("catboost/libs/metrics", "*.cpp"):
        owner = None
        for match in token.finditer(source.code(relative)):
            group = match.lastgroup
            value = match.group(group)
            if group in ("definition", "case"):
                owner = value
                continue
            if group in ("common", "constant"):
                param = border_parameter(source) if group == "constant" else value
                items.add("parameter", "metric", f"common.{param}", relative)
                continue
            if owner is None:
                raise CannotGenerate(f"source file {relative}: metric parameter without an owner")
            param = value.lower() if group == "combo" else value
            items.add("parameter", "metric", f"{owner}.{param}", relative)


def enumerators(code: str):
    """[(enum name, [(enumerator, start of its text, end)])] of comment-free code."""
    for declared in re.finditer(r"\benum\s+(?:(?:class|struct)\s+)?(\w+)\s*(?::\s*\w+\s*)?\{", code):
        position, members = declared.end(), []
        while position < len(code) and code[position] != "}":
            end = scan_to(code, position, ",}")
            match = re.match(r"\s*([A-Za-z_]\w*)", code[position:end])
            if match:
                members.append(match.group(1))
            position = end + 1 if code[end:end + 1] == "," else end
        yield declared.group(1), members


def formats_and_algorithms(source: Source, items: Items) -> None:
    model = "catboost/libs/model/enums.h"
    raw = source.text(model)
    for name, members in enumerators(source.code(model)):
        if name != "EModelType":
            continue
        for member in members:
            comment = re.search(rf"^\s*{member}\s*/\*(.*?)\*/", raw, re.MULTILINE)
            aliases = re.findall(r"\"([^\"]*)\"", comment.group(1)) if comment else []
            items.add("format", "model", member, model, aliases)
    column = "catboost/libs/column_description/column.h"
    for name, members in enumerators(source.code(column)):
        if name == "EColumn":
            for member in members:
                items.add("format", "column", member, column)
    enums = OPTIONS + "enums.h"
    for name, members in enumerators(source.code(enums)):
        for member in members:
            items.add("algorithm", name, member, enums)


def platforms(source: Source, items: Items) -> None:
    for relative in source.files("catboost", "**/CMakeLists.*.txt"):
        match = re.fullmatch(r"CMakeLists\.(.+)\.txt", relative.rsplit("/", 1)[-1])
        if match:
            items.add("platform", "cmake", match.group(1), relative)


def public_methods(code: str, name: str) -> list:
    declared = re.search(rf"\bclass\s+{name}\b[^;{{]*\{{", code)
    if not declared:
        return []
    position, public, found = declared.end(), False, []
    while position < len(code) and code[position] != "}":
        label = re.compile(r"\s*(public|private|protected)\s*:(?!:)").match(code, position)
        if label:
            public = label.group(1) == "public"
            position = label.end()
            continue
        end = scan_to(code, position, ";{}")
        header = code[position:end]
        if code[end:end + 1] == "{":
            end = scan_to(code, end + 1, "}")
        elif code[end:end + 1] == "}":
            break
        method = re.search(r"(~?\b\w+)\s*\(", header)
        if public and method and method.group(1).lstrip("~") != name \
                and not header.lstrip().startswith(("using", "typedef", "friend")):
            found.append(method.group(1))
        position = end + 1
    return found


def operations(source: Source, items: Items) -> None:
    for scope, header in (("c-api-model", MODEL_API + "c_api.h"),
                          ("c-api-train", "catboost/libs/train_interface/catboost_api.h")):
        code = "\n".join("" if line.lstrip().startswith("#") else line
                         for line in source.code(header).splitlines())
        for match in re.finditer(r"\bCATBOOST_API\b[^;({]*?\b(\w+)\s*\(", code):
            items.add("operation", scope, match.group(1), header)
    wrapper = MODEL_API + "wrapped_calcer.h"
    for method in public_methods(source.code(wrapper), "ModelCalcerWrapper"):
        items.add("operation", "cpp-api", method, wrapper)
    for relative in source.files("catboost/app", "*.cpp"):
        stem = relative.rsplit("/", 1)[-1][:-4]
        if stem == "main":
            prefix = ""
        elif stem.startswith("mode_"):
            prefix = stem[5:].replace("_", "-") + "."
        else:
            continue
        for match in re.finditer(r"\bAddMode\(\s*\"([^\"]*)\"", source.code(relative)):
            items.add("operation", "cli", prefix + match.group(1), relative)


def library_files(source: Source, *patterns: str) -> list:
    return [relative for directory in ("catboost/libs", "catboost/private/libs")
            for pattern in patterns for relative in source.files(directory, f"**/{pattern}")]


def loss_parameters(source: Source, items: Items) -> None:
    call = r"\b(?:GetLossParamsMap|GetParamsMap)\(\)"
    for relative in library_files(source, "*.cpp", "*.h"):
        if "/ut/" in relative:
            continue
        code = source.code(relative)
        names = []
        for match in re.finditer(r"\bGetParamOrDefault\s*\(", code):
            comma = scan_to(code, match.end(), ",")
            second = re.match(r",\s*\"([^\"]*)\"", code[comma:])
            if second:
                names.append(second.group(1))
        variables = {"lossParams", "metricParams"}
        variables.update(re.findall(rf"\b(\w+)\s*=\s*[^;=]*?{call}\s*;", code))
        variables.update(re.findall(rf"\b(\w+)\(\s*[\w.>-]*?{call}\s*\)", code))
        owner = rf"(?:{call}|(?<![\w.>])(?:{'|'.join(sorted(variables))}))"
        names += re.findall(rf"{owner}\s*\.\s*(?:find|contains|at)\s*\(\s*\"([^\"]*)\"", code)
        for name in names:
            items.add("parameter", "metric", f"loss.{name}", relative)


def function_body(code: str, header: str):
    """Body of the first function definition whose header matches, else None."""
    match = re.search(header + r"\s*\([^()]*\)\s*\{", code)
    return code[match.end():scan_to(code, match.end(), "}")] if match else None


def switch_returns(body: str) -> list:
    """[([case names], has default, returned expression)] of the switch of a function."""
    groups, cases, default = [], [], False
    for match in re.finditer(r"\bcase\s+ELossFunction::(\w+)|\b(default)\s*:|\breturn\s+([^;]*);", body):
        if match.group(1):
            cases.append(match.group(1))
        elif match.group(2):
            default = True
        else:
            groups.append((cases, default, match.group(3).strip()))
            cases, default = [], False
    return groups


def metric_classes(source: Source, items: Items) -> None:
    code = "\n".join(source.code(f) for f in source.files("catboost/libs/metrics", "*.cpp"))
    dispatch = function_body(code, r"\bTVector<TParamSet>\s+ValidParamSets")
    if dispatch is None:
        return
    skipped = set()
    skip = function_body(code, r"\bbool\s+IsSkipInMetricsParamsExport")
    for cases, _, returned in switch_returns(skip or ""):
        if returned == "true":
            skipped.update(cases)
    returns, pending = {}, [dispatch]
    while pending:
        for cases, default, returned in switch_returns(pending.pop(0)):
            for case in cases:
                returns.setdefault(case, returned)
            delegate = re.fullmatch(r"(\w+)\(\s*\w+\s*\)", returned)
            if default and delegate:
                body = function_body(code, rf"\bTVector<TParamSet>\s+{delegate.group(1)}")
                pending.extend([body] if body is not None else [])
    enums = OPTIONS + "enums.h"
    losses = [m for name, members in enumerators(source.code(enums)) if name == "ELossFunction"
              for m in members]
    for loss in losses:
        if loss in skipped:
            continue
        returned = returns.get(loss, "")
        if returned == "{}":
            continue
        owner = re.fullmatch(r"(\w+)::ValidParamSets\(\)", returned)
        body = owner and function_body(code, rf"\b{owner.group(1)}::ValidParamSets")
        if body is None:
            raise CannotGenerate(f"source: no parameter sets found for the metric {loss}")
        for match in re.finditer(r"\bTParamSet\s*\{", body):
            literals = re.findall(r"\"([^\"]*)\"", body[match.end():scan_to(body, match.end(), "}")])
            if literals:
                items.add("feature", "python", f"catboost.metrics.{loss}{literals[-1]}",
                          "catboost/libs/metrics/metric.cpp")


def data_formats(source: Source, scope: str, factory: str, items: Items) -> None:
    for relative in library_files(source, "*.cpp"):
        for name in re.findall(rf"\b{factory}::TRegistrator<[^;()\"]*>\s*\w+\s*\(\s*\"([^\"]+)\"",
                               source.code(relative)):
            items.add("format", scope, name, relative)


def documented_formats(source: Source, items: Items) -> None:
    for kind in ("input", "output"):
        for page in source.files("catboost/docs/en/concepts", f"{kind}-data_*.md"):
            items.add("format", "file", page.rsplit("/", 1)[-1][:-3], page)


def collect(source: Source) -> dict:
    """Every list is gathered on its own, so that an empty one is noticed."""
    lists = {}

    def of(name: str) -> Items:
        return lists.setdefault(name, Items())

    signatures = python_features(source, of("feature:python"))
    signatures += python_exports(source, of("feature:export"))
    metric_classes(source, of("feature:metric-class"))
    for page in source.files("catboost/docs/en/concepts", "*.md"):
        of("feature:docs").add("feature", "docs", page.rsplit("/", 1)[-1][:-3], page)
    training_parameters(source, of("parameter:training"))
    cli_parameters(source, of("parameter:cli"))
    metric_parameters(source, of("parameter:metric"))
    loss_parameters(source, of("parameter:loss"))
    python_parameters(source, of("parameter:python"), of("parameter:method"), signatures)
    formats_and_algorithms(source, of("formats and algorithms"))
    for scope, factory in (("dataset", "TDatasetLoaderFactory"),
                           ("pairs", "TPairsDataLoaderFactory"),
                           ("baseline", "TBaselineReaderFactory")):
        data_formats(source, scope, factory, of(f"format:{scope}"))
    documented_formats(source, of("format:file"))
    platforms(source, of("platform:cmake"))
    operations(source, of("operation"))

    shared = lists.pop("formats and algorithms")
    modes = lists.pop("operation")
    items = Items()
    for part in (*lists.values(), shared, modes):
        items.merge(part)

    empty = {name for name, part in lists.items() if not part.found}
    present = {f"{i['kind']}:{i['scope']}" for i in (*shared.found.values(), *modes.found.values())}
    present |= {i["kind"] for i in shared.found.values()}
    empty |= {name for name in ("format:model", "format:column", "algorithm", "operation:c-api-model",
                                "operation:c-api-train", "operation:cpp-api", "operation:cli")
              if name not in present}
    if empty:
        raise CannotGenerate(f"source has no items for: {', '.join(sorted(empty))}")
    return items.found


# ---- links to upstream tests -------------------------------------------------------------------

def words(text: str) -> list:
    return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", text)]


def match_words(item: dict) -> list:
    name = item["name"]
    if item["scope"] == "python" and item["kind"] == "feature":
        name = name.rsplit(".", 1)[-1]
    elif item["scope"] == "metric":
        owner, _, param = name.partition(".")
        owner = re.sub(r"^T(?=[A-Z])|(?:Caching)?Metric$", "", owner)
        name = param if owner == "common" else f"{owner}_{param}"
    return words(name)


class TestIndex:
    """Tests of catboost/ indexed by the words of their suite and test names."""

    def __init__(self, entries: list):
        self.tests = []
        self.by_word = {}
        for entry in entries:
            if not entry["upstream_test_id"].startswith("catboost/"):
                continue  # tests of library/ and util/ would only match by coincidence
            parts = entry["upstream_test_id"].split("::")[1:]
            tokens = [w for part in parts for w in words(part)]
            index = len(self.tests)
            self.tests.append((entry["id"], tokens, words(parts[-1]) if parts else []))
            for word in set(tokens):
                self.by_word.setdefault(word, []).append(index)

    def candidates(self, wanted: list) -> list:
        """IDs of tests named test_<name>; for names of 4+ letters also of tests containing it."""
        if not wanted:
            return []
        ranked = []
        size, long_enough = len(wanted), len("".join(wanted)) >= 4
        for index in self.by_word.get(wanted[0], ()):
            test_id, tokens, last = self.tests[index]
            exact = last in (["test", *wanted], [*wanted, "test"])
            inside = long_enough and any(tokens[i:i + size] == wanted
                                         for i in range(len(tokens) - size + 1))
            if exact or inside:
                ranked.append((not exact, len(tokens), test_id))
        return sorted(test_id for _, _, test_id in sorted(ranked)[:MAX_CANDIDATES])


# ---- registry ----------------------------------------------------------------------------------

def id_prefix(item: dict) -> tuple:
    group = f"{item['kind']}:{item['scope']}"
    if group in AREAS:
        return AREAS[group]
    if item["kind"] == "algorithm":
        return "TRAINING", re.sub(r"[^A-Z0-9]", "", item["scope"].upper())
    owner = item["name"].partition(".")[0]
    return "METRICS", re.sub(r"[^A-Z0-9]", "", owner.upper())


class IdAllocator:
    """Numbers new keys after the highest number already used with the same AREA-NAME."""

    def __init__(self, used: list):
        self.highest = {}
        for value in used:
            prefix, _, number = value.rpartition("-")
            if number.isdigit():
                self.highest[prefix] = max(self.highest.get(prefix, 0), int(number))

    def next(self, area: str, base: str) -> str:
        prefix, suffix = f"{area}-{base}", 1
        while self.highest.get(prefix, 0) >= 999:
            suffix += 1
            prefix = f"{area}-{base}{suffix}"
        self.highest[prefix] = self.highest.get(prefix, 0) + 1
        return f"{prefix}-{self.highest[prefix]:03d}"


KEPT = ("id", "status", "csharp_counterpart", "tests", "platform", "acceptance_criterion",
        "not_feature_reason")


def build_entries(found: dict, tests: TestIndex, previous: dict) -> list:
    allocator = IdAllocator([e["id"] for e in previous.values()])
    entries = []
    for key in sorted(found):
        item = found[key]
        old = previous.get(key)
        ids = tests.candidates(match_words(item))
        entry = {
            "id": old["id"] if old else allocator.next(*id_prefix(item)),
            "kind": item["kind"],
            "scope": item["scope"],
            "name": item["name"],
            "key": key,
            "aliases": sorted(item["aliases"]),
            "source": {"sha": SHA, "path": item["path"]},
            "csharp_counterpart": None,
            "platform": "any",
            "upstream_tests": {"status": "candidate-unverified" if ids else "none-found", "ids": ids},
            "tests": [],
            "status": "not-ported",
            "acceptance_criterion": ACCEPTANCE[item["kind"]],
            "not_feature_reason": None,
            "notes": RISK_NOTE if key == RISK_KEY else None,
        }
        if old:
            entry.update({field: old[field] for field in KEPT if field in old})
            if old.get("notes") is not None:
                entry["notes"] = old["notes"]
            if (old.get("upstream_tests") or {}).get("status") == "verified":
                entry["upstream_tests"] = old["upstream_tests"]
        entries.append(entry)
    return entries


def read_entries(path: Path) -> list:
    try:
        entries = json.loads(path.read_text(encoding="utf-8-sig"))["entries"]
        if not all(isinstance(e, dict) for e in entries):
            raise TypeError("an entry is not an object")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CannotGenerate(f"{path.name} cannot be read: {error!r}") from error
    return entries


def generate(source: Path, out: Path, tests: Path) -> dict:
    if not source.is_dir():
        raise CannotGenerate(f"source directory {source} does not exist")
    found = collect(Source(source))
    previous = {}
    if out.exists():
        previous = {e["key"]: e for e in read_entries(out) if "key" in e and "id" in e}
    index = TestIndex(read_entries(tests))
    return {"schema_version": 1, "source_sha": SHA, "entries": build_entries(found, index, previous)}


def copy_from_image(target: Path) -> None:
    try:
        producer = subprocess.Popen(
            ["docker", "run", "--rm", IMAGE, "tar", "-C", IMAGE_SOURCE, "-cf", "-", "catboost"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        extractor = subprocess.run(["tar", "-C", str(target), "-xf", "-"], stdin=producer.stdout,
                                   capture_output=True, check=False)
        producer.stdout.close()
        errors = producer.stderr.read().decode(errors="replace")
        code = producer.wait()
    except OSError as error:
        raise CannotGenerate(f"source: cannot run docker for image {IMAGE}: {error}") from error
    if code != 0 or extractor.returncode != 0:
        raise CannotGenerate(f"source: cannot copy sources from image {IMAGE}: {errors.strip()}")


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, help="upstream root; default: copied from the image")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--tests", type=Path, default=DEFAULT_TESTS)
    args = parser.parse_args(argv)
    try:
        if args.source is not None:
            registry = generate(args.source, args.out, args.tests)
        else:
            with tempfile.TemporaryDirectory() as temp:
                copy_from_image(Path(temp))
                registry = generate(Path(temp), args.out, args.tests)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(registry, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
    except (CannotGenerate, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CANNOT_GENERATE
    print(f"inventory_upstream_features: wrote {len(registry['entries'])} entries to {args.out}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
