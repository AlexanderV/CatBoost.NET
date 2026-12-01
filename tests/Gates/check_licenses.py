#!/usr/bin/env python3
"""Fails when a package or pinned tool has no verified, allowed license.

Contract (command line, inputs, registry format, output, exit codes): tests/Gates/README.md.
"""

import argparse
import datetime
import json
import os
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_CANNOT_CHECK = 2

ALLOWED_LICENSES = frozenset({"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause"})
ECOSYSTEMS = ("nuget", "npm", "dotnet-sdk")
SCOPES = ("tool", "shipped")
PROJECT_DIRECTORIES = ("src", "tests", "benchmarks")
REGISTRY = "registry/licenses.json"
NPM_LOCK = "tests/Gates/package-lock.json"


class CannotCheck(Exception):
    pass


def read_json(path: Path):
    if not path.is_file():
        raise CannotCheck(f"{path} does not exist")
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise CannotCheck(f"{path} cannot be read: {error}") from error


def parsed(path: Path, parse):
    """Applies `parse` to the JSON of a file; any unexpected shape stops the check."""
    value = read_json(path)
    try:
        return parse(value)
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise CannotCheck(f"{path} does not match the expected format: {error!r}") from error


def package_key(ecosystem: str, name: str, version: str) -> tuple:
    return ecosystem, name.lower() if ecosystem == "nuget" else name, version


def text(record: dict, field: str) -> str:
    value = record[field]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field}' must be a non-empty string")
    return value


def parse_registry(registry: dict) -> dict:
    if registry["schema_version"] != 1:
        raise ValueError("schema_version must be 1")
    records = {}
    for record in registry["packages"]:
        ecosystem = text(record, "ecosystem")
        if ecosystem not in ECOSYSTEMS:
            raise ValueError(f"unknown ecosystem '{ecosystem}'")
        key = package_key(ecosystem, text(record, "name"), text(record, "version"))
        if key in records:
            raise ValueError(f"two records for {' '.join(key)}")
        text(record, "license")
        text(record, "evidence")
        approval = record.get("approval")
        if approval is not None:
            for field in ("by", "reason"):
                text(approval, field)
            date = text(approval, "date")
            if datetime.date.fromisoformat(date).isoformat() != date:
                raise ValueError("'date' must be YYYY-MM-DD")
            if text(approval, "scope") not in SCOPES:
                raise ValueError(f"unknown scope '{approval['scope']}'")
        records[key] = record
    return records


def find_projects(root: Path) -> list[Path]:
    projects = [
        project
        for directory in PROJECT_DIRECTORIES
        for project in sorted((root / directory).rglob("*.csproj"))
        if not {"bin", "obj"}.intersection(project.relative_to(root).parts[:-1])
    ]
    if not any(project.relative_to(root).parts[0] == "src" for project in projects):
        raise CannotCheck(f"there are no projects under src of {root}")
    return projects


def locked_packages(lock: dict) -> set:
    return {
        (name, entry["resolved"])
        for dependencies in lock["dependencies"].values()
        for name, entry in dependencies.items()
        if entry["type"] != "Project"
    }


def has_runtime_files(entry: dict) -> bool:
    """`_._` is the NuGet placeholder of an empty asset group."""
    return any(
        not path.endswith("/_._")
        for group in ("runtime", "native", "runtimeTargets")
        for path in entry.get(group, {})
    )


def shipped_packages(assets: dict) -> set:
    """What a project under src/ passes on to its users, from its restored dependency graph."""
    packages = {}
    for target in assets["targets"].values():
        for identity, entry in target.items():
            if entry["type"] == "package":
                name, version = identity.split("/")
                packages.setdefault(name.lower(), []).append((version, entry))

    pending = [
        name.lower()
        for framework in assets["project"]["frameworks"].values()
        for name, dependency in framework.get("dependencies", {}).items()
        if dependency.get("target") == "Package" and dependency.get("suppressParent") != "All"
    ]
    pending += [
        name
        for name, versions in packages.items()
        if any(has_runtime_files(entry) for _, entry in versions)
    ]

    shipped = set()
    visited = set()
    while pending:
        name = pending.pop()
        if name in visited:
            continue
        visited.add(name)
        for version, entry in packages.get(name, []):
            shipped.add(package_key("nuget", name, version))
            pending += [dependency.lower() for dependency in entry.get("dependencies", {})]
    return shipped


def local_tools(manifest: dict) -> set:
    return {(name, tool["version"]) for name, tool in manifest["tools"].items()}


def nuspec_license(packages: Path, name: str, version: str) -> str | None:
    """The license expression of a package; None when it is given as a file or a URL."""
    identifier = name.lower()
    nuspec = packages / identifier / version.lower() / f"{identifier}.nuspec"
    if not nuspec.is_file():
        raise CannotCheck(f"the nuspec of {name} {version} is not in {packages}: {nuspec}")
    try:
        element = ElementTree.parse(nuspec).getroot().find("{*}metadata/{*}license")
    except (OSError, ElementTree.ParseError) as error:
        raise CannotCheck(f"the nuspec {nuspec} cannot be read: {error}") from error
    if element is None or element.get("type") != "expression":
        return None
    return (element.text or "").strip()


def nuget_usages(root: Path, packages: Path) -> list[tuple]:
    """(ecosystem, name, version, use, license in the metadata) of every NuGet package and tool."""
    found = {}
    shipped = set()
    for project in find_projects(root):
        directory = project.parent
        lock = directory / "packages.lock.json"
        assets = directory / "obj" / "project.assets.json"
        for name, version in parsed(lock, locked_packages):
            found.setdefault(package_key("nuget", name, version), (name, version))
        if not assets.is_file():
            raise CannotCheck(f"{assets} does not exist: run `dotnet restore`")
        if project.relative_to(root).parts[0] == "src":
            shipped |= parsed(assets, shipped_packages)

    manifest = root / ".config" / "dotnet-tools.json"
    if manifest.exists():
        for name, version in parsed(manifest, local_tools):
            found.setdefault(package_key("nuget", name, version), (name, version))

    return [
        ("nuget", name, version, "shipped" if key in shipped else "tool",
         nuspec_license(packages, name, version))
        for key, (name, version) in found.items()
    ]


def npm_packages(lock: dict) -> set:
    return {
        (path.rsplit("node_modules/", 1)[1], entry["version"], entry.get("license"))
        for path, entry in lock["packages"].items()
        if "node_modules/" in path
    }


def npm_usages(root: Path) -> list[tuple]:
    path = root / NPM_LOCK
    packages = parsed(path, npm_packages)
    if not packages:
        raise CannotCheck(f"{path} lists no packages")
    return [("npm", name, version, "tool", license_id) for name, version, license_id in packages]


def sdk_usages(root: Path) -> list[tuple]:
    version = parsed(root / "global.json", lambda settings: text(settings["sdk"], "version"))
    return [("dotnet-sdk", "dotnet-sdk", version, "tool", None)]


def violations_of(usage: tuple, records: dict) -> list[str]:
    ecosystem, name, version, use, metadata = usage
    prefix = f"violation: {ecosystem} {name} {version} ({use})"
    record = records.get(package_key(ecosystem, name, version))
    if record is None:
        return [f"{prefix}: no-record: there is no record in {REGISTRY}"]

    found = []
    license_id = record["license"]
    if metadata is not None and metadata != license_id:
        found.append(
            f"{prefix}: license-mismatch: the record says {license_id}, the package says {metadata}")
    approval = record.get("approval")
    covered = approval is not None and (approval["scope"] == "shipped" or use == "tool")
    if license_id not in ALLOWED_LICENSES and not covered:
        found.append(
            f"{prefix}: license-not-allowed: {license_id} needs an approval of the product owner "
            f"that covers {use} use")
    return found


def check(root: Path, packages: Path) -> list[str]:
    usages = nuget_usages(root, packages) + npm_usages(root) + sdk_usages(root)
    records = parsed(root / REGISTRY, parse_registry)
    return [violation for usage in sorted(usages, key=lambda usage: usage[:3])
            for violation in violations_of(usage, records)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="License gate for packages and pinned tools.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="repository root to check (default: the repository of this script)",
    )
    parser.add_argument(
        "--packages",
        type=Path,
        default=Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget" / "packages"),
        help="NuGet global packages folder (default: NUGET_PACKAGES or ~/.nuget/packages)",
    )
    arguments = parser.parse_args(argv)
    try:
        violations = check(arguments.root.resolve(), arguments.packages.resolve())
    except (CannotCheck, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_CANNOT_CHECK
    if violations:
        print("\n".join(violations), file=sys.stderr)
        return EXIT_VIOLATIONS
    print("check_licenses: ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
