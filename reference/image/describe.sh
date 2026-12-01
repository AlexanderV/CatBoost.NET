#!/usr/bin/env bash
# Prints the description of this reference build as JSON. Values that can be
# queried (commit, tool versions, binary hash) are read from the image itself.
set -euo pipefail

exec python3 -I - <<'PY'
import hashlib
import json
import os
import platform
import re
import subprocess

home = os.environ["REFERENCE_HOME"]
build = os.path.join(home, "build")


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def first_line(*command):
    return run(*command).splitlines()[0]


def read(*parts):
    with open(os.path.join(home, *parts), encoding="utf-8") as stream:
        return stream.read()


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def cmake_cache(*names):
    values = {}
    with open(os.path.join(build, "CMakeCache.txt"), encoding="utf-8") as stream:
        for line in stream:
            match = re.match(r"^([A-Za-z0-9_]+):[A-Z]+=(.*)$", line.rstrip("\n"))
            if match and match.group(1) in names:
                values[match.group(1)] = match.group(2)
    return {name: values.get(name) for name in names}


def conan_packages():
    listing = json.loads(run("conan", "list", "*/*#*:*#*", "--format=json"))
    packages = []
    for reference, recipe in listing["Local Cache"].items():
        for revision, content in recipe.get("revisions", {}).items():
            packages.append({
                "reference": f"{reference}#{revision}",
                "package_ids": sorted(content.get("packages", {})),
            })
    return sorted(packages, key=lambda package: package["reference"])


version = run("catboost", "--version")
commit = re.search(r"^\s*Commit: ([0-9a-f]+)", version, re.MULTILINE)
profile = [line for line in read("conan", "conan.profile").splitlines() if line and not line.startswith("#")]
os_release = dict(
    line.split("=", 1) for line in open("/etc/os-release", encoding="utf-8").read().splitlines() if "=" in line
)

description = {
    "catboost": {
        "tag": os.environ["CATBOOST_TAG"],
        "sha": run("git", "-C", os.path.join(home, "src"), "rev-parse", "HEAD"),
        "binary_reported_commit": commit.group(1) if commit else None,
        "binary_sha256": sha256(os.path.join(build, "catboost", "app", "catboost")),
    },
    "configuration": {
        "target": "catboost",
        "cmake": cmake_cache(
            "CMAKE_BUILD_TYPE", "CMAKE_GENERATOR", "CMAKE_POSITION_INDEPENDENT_CODE",
            "CATBOOST_COMPONENTS", "HAVE_CUDA", "CATBOOST_MAX_LINK_JOBS",
        ),
        "toolchain_file": "ci/toolchains/clangs.toolchain",
    },
    "compiler": {
        "clang": first_line("clang-18", "--version"),
        "linker": first_line("ld.lld-18", "--version"),
        "cmake": first_line("cmake", "--version"),
        "ninja": run("ninja", "--version"),
        "python": platform.python_version(),
    },
    "dependencies": {
        "conan": os.environ["REFERENCE_CONAN_VERSION"],
        "conan_profile": profile,
        "conan_lock_sha256": sha256(os.path.join(home, "conan", "conan.lock")),
        "conan_packages": conan_packages(),
        "apt_snapshot": os.environ["REFERENCE_APT_SNAPSHOT"],
    },
    "platform": {
        "os": os_release["PRETTY_NAME"].strip('"'),
        "arch": platform.machine(),
        "libc": " ".join(platform.libc_ver()),
    },
    "base_image": os.environ["REFERENCE_BASE_IMAGE"],
    "backends": ["cpu"],
    "simd": "sse4.2 baseline, avx2+fma dispatch",
    "threads": int(os.environ["CATBOOST_REFERENCE_THREADS"]),
    "build_metrics": {
        "method": "cgroup v2 of each build step: memory.peak (page cache included); "
                  "anon from memory.stat and memory.swap.current sampled every second",
        "jobs": int(read("metrics", "jobs")),
        "configure": json.loads(read("metrics", "configure.json")),
        "compile": json.loads(read("metrics", "compile.json")),
    },
}
print(json.dumps(description, indent=2))
PY
