#!/usr/bin/env bash
# Pushes the verified reference image to GitHub Container Registry; with
# --instrumented, the instrumented image built on top of it.
# Run by the product owner in Git Bash on Windows after `docker login ghcr.io`.
# Reads only reference.lock next to this script; writes nothing to the repository.
# Usage: reference/publish.sh [--dry-run] [--instrumented] [--image <local-image>]
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
lock=$dir/reference.lock
local_image=
dry_run=0
instrumented=0

usage() { echo "usage: publish.sh [--dry-run] [--instrumented] [--image <local-image>]" >&2; exit 2; }
fail() { echo "publish: $*" >&2; exit 1; }

while (( $# > 0 )); do
    case $1 in
        --dry-run) dry_run=1; shift ;;
        --instrumented) instrumented=1; shift ;;
        --image) [[ -n ${2:-} ]] || usage; local_image=$2; shift 2 ;;
        *) usage ;;
    esac
done

if (( ! dry_run )); then
    case $(uname -s) in
        MINGW* | MSYS*) ;;
        *) fail "publish only from Git Bash on Windows (use --dry-run elsewhere)" ;;
    esac
fi

# reference.lock holds one key per line, so no JSON tool is needed on Windows.
value() { sed -n -E "s/^[[:space:]]*\"$1\": \"([^\"]*)\",?\r?$/\1/p" "$lock"; }

expected_id=$(value image_id)
repository=$(value repository)
tag=$(value tag | head -n 1)
[[ -n $expected_id && -n $repository && -n $tag ]] || fail "cannot read the image from $lock"
[[ $(value result) == match && $(value compared_image_id) == "$expected_id" ]] ||
    fail "$lock records no matching release comparison for $expected_id; run compare.sh"

if (( instrumented )); then
    [[ $(value instrumented_base_image_id) == "$expected_id" ]] ||
        fail "$lock records no instrumented image built on $expected_id; run build-instrumented.sh"
    patch_sha=$(sha256sum "$dir/instrumented/upstream.patch" | cut -d ' ' -f 1)
    [[ $(value instrumented_patch_sha256) == "$patch_sha" ]] ||
        fail "upstream.patch is not the one the instrumented image was built from; run build-instrumented.sh"
    expected_id=$(value instrumented_image_id)
    tag=$(value instrumented_tag)
    default_image=catboost-reference-instrumented:v1.2.10
else
    default_image=catboost-reference:v1.2.10
fi
local_image=${local_image:-$default_image}

actual_id=$(docker image inspect --format '{{.Id}}' "$local_image") || fail "no local image $local_image"
[[ $actual_id == "$expected_id" ]] || fail "image ID mismatch: expected $expected_id, actual $actual_id"

target=$repository:$tag
echo "image ID: $actual_id"

if (( dry_run )); then
    echo "dry run, nothing is tagged or pushed:"
    echo "  docker tag $local_image $target"
    echo "  docker push $target"
    echo "  docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' $target"
    exit 0
fi

docker tag "$local_image" "$target"
docker push "$target"
digest=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$target" |
    grep -F "$repository@" | head -n 1) || true
[[ -n $digest ]] || fail "docker reports no repository digest for $target"
echo "published digest: $digest"
