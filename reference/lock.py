#!/usr/bin/env python3
"""Reads and writes reference.lock. Used by build.sh, build-instrumented.sh, verify.sh and compare.sh.

The "instrumented" section describes the instrumented image built on top of the
reference image. publish.sh reads the file line by line, so the names of its keys
are not used anywhere else.
"""

import argparse
import hashlib
import json
import sys

REGISTRY_IMAGE = "ghcr.io/alexanderv/catboost-reference"
LOCAL_IMAGE = "catboost-reference"
IMAGE_TAG = "v1.2.10"
INSTRUMENTED_TAG = "v1.2.10-instrumented"
MISSING = "<missing>"


def load(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def save(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(content, stream, indent=2)
        stream.write("\n")


def sha256(path):
    with open(path, "rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def differences(expected, actual, path):
    """Yields (field, expected, actual) for every leaf where the two values differ."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in list(expected) + [key for key in actual if key not in expected]:
            yield from differences(expected.get(key, MISSING), actual.get(key, MISSING), f"{path}.{key}")
    elif isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        for index, (left, right) in enumerate(zip(expected, actual)):
            yield from differences(left, right, f"{path}[{index}]")
    elif type(expected) is not type(actual) or expected != actual:
        yield path, expected, actual


def write(args):
    """Records a finished build. Results bound to another image are discarded.

    A lock that records a published image is the committed record of that image
    and is never rewritten.
    """
    try:
        previous = load(args.lock)
    except FileNotFoundError:
        previous = {}
    previous_image = previous.get("image", {})
    published = previous_image.get("published_digest")
    if published is not None:
        print(f"{args.lock} was not rewritten: it records the published image {published}; "
              "delete reference.lock to record this build")
        return
    same_image = previous_image.get("image_id") == args.image_id

    wall_seconds = args.wall_seconds
    if wall_seconds is None and same_image:
        wall_seconds = previous_image.get("no_cache_build_seconds")

    instrumented = {"instrumented": previous["instrumented"]} if same_image and "instrumented" in previous else {}
    save(args.lock, {
        "image": {
            "repository": REGISTRY_IMAGE,
            "tag": IMAGE_TAG,
            "image_id": args.image_id,
            "size_bytes": args.size_bytes,
            "unpacked_bytes": args.unpacked_bytes,
            "no_cache_build_seconds": wall_seconds,
            "published_digest": None,
        },
        "description": load(args.description),
        "release_comparison": previous.get("release_comparison") if same_image else None,
        **instrumented,
    })
    print(f"recorded in {args.lock}")


def instrumented(args):
    """Records a finished instrumented build and leaves every other section as it is.

    As with the reference image, the record of a published image is never rewritten.
    """
    content = load(args.lock)
    published = content.get("instrumented", {}).get("instrumented_published_digest")
    if published is not None:
        print(f"{args.lock} was not rewritten: it records the published instrumented image {published}; "
              "delete its 'instrumented' section to record this build")
        return 0
    base = content["image"]["image_id"]
    if args.base_image_id != base:
        print(f"mismatch: the instrumented image is built on {args.base_image_id}, "
              f"{args.lock} records {base}", file=sys.stderr)
        return 1
    content["instrumented"] = {
        "instrumented_tag": INSTRUMENTED_TAG,
        "instrumented_image_id": args.image_id,
        "instrumented_base_image_id": args.base_image_id,
        "instrumented_binary_sha256": load(args.description)["catboost"]["binary_sha256"],
        "instrumented_patch_sha256": sha256(args.patch),
        "instrumented_published_digest": None,
    }
    save(args.lock, content)
    print(f"recorded in {args.lock}")
    return 0


def comparison(args):
    content = load(args.lock)
    content["release_comparison"] = load(args.result)
    save(args.lock, content)


def image_failures(args, field, expected_id, sha):
    """Yields the mismatches of the image ID and of the commit the binary reports."""
    # A pulled image carries the published manifest digest in RepoDigests; with the
    # classic Docker image store its .Id is the config digest instead.
    candidates = [args.image_id] + [reference.rsplit("@", 1)[1] for reference in args.repo_digest if "@" in reference]
    if expected_id not in candidates:
        yield field, expected_id, args.image_id

    with open(args.version_output, encoding="utf-8") as stream:
        version = stream.read()
    if f"Commit: {sha}" not in version:
        reported = next((line.strip() for line in version.splitlines() if "Commit:" in line), MISSING)
        yield "catboost --version", f"Commit: {sha}", reported


def verify(args):
    content = load(args.lock)
    expected = content["description"]
    sha = expected["catboost"]["sha"]
    if args.instrumented:
        section = content.get("instrumented")
        if section is None:
            print(f"mismatch: instrumented: {args.lock} has no such section; run build-instrumented.sh",
                  file=sys.stderr)
            return 1
        # The instrumented image differs from the reference image in the binary only.
        expected = {**expected, "catboost": {**expected["catboost"],
                                             "binary_sha256": section["instrumented_binary_sha256"]}}
        failures = list(differences(expected, load(args.description), "description"))
        failures += image_failures(args, "instrumented.instrumented_image_id", section["instrumented_image_id"], sha)
        for field, expected_value, actual in (
                ("instrumented.instrumented_base_image_id", content["image"]["image_id"],
                 section["instrumented_base_image_id"]),
                ("upstream.patch", section["instrumented_patch_sha256"], sha256(args.patch)),
                ("upstream.patch in the image", section["instrumented_patch_sha256"], args.image_patch_sha256)):
            if expected_value != actual:
                failures.append((field, expected_value, actual))
    else:
        failures = list(differences(expected, load(args.description), "description"))
        failures += image_failures(args, "image.image_id", content["image"]["image_id"], sha)

    for field, expected, actual in failures:
        print(f"mismatch: {field}: expected {json.dumps(expected)}, actual {json.dumps(actual)}", file=sys.stderr)
    return 1 if failures else 0


def get(args):
    value = load(args.lock)
    for key in args.key.split("."):
        value = value[key]
    print(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", required=True)
    commands = parser.add_subparsers(required=True)

    command = commands.add_parser("write")
    command.add_argument("--description", required=True)
    command.add_argument("--image-id", required=True)
    command.add_argument("--size-bytes", type=int, required=True)
    command.add_argument("--unpacked-bytes", type=int, required=True)
    command.add_argument("--wall-seconds", type=int)
    command.set_defaults(handler=write)

    command = commands.add_parser("instrumented")
    command.add_argument("--description", required=True)
    command.add_argument("--image-id", required=True)
    command.add_argument("--base-image-id", required=True)
    command.add_argument("--patch", required=True)
    command.set_defaults(handler=instrumented)

    command = commands.add_parser("comparison")
    command.add_argument("--result", required=True)
    command.set_defaults(handler=comparison)

    command = commands.add_parser("verify")
    command.add_argument("--description", required=True)
    command.add_argument("--image-id", required=True)
    command.add_argument("--repo-digest", action="append", default=[])
    command.add_argument("--version-output", required=True)
    command.add_argument("--instrumented", action="store_true")
    command.add_argument("--patch")
    command.add_argument("--image-patch-sha256")
    command.set_defaults(handler=verify)

    command = commands.add_parser("get")
    command.add_argument("key")
    command.set_defaults(handler=get)

    args = parser.parse_args()
    return args.handler(args) or 0


if __name__ == "__main__":
    sys.exit(main())
