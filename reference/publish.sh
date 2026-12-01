#!/usr/bin/env bash
# Pushes the verified reference image to GitHub Container Registry.
# Run by the product owner in Git Bash on Windows after `docker login ghcr.io`.
# Reads only reference.lock next to this script; writes nothing to the repository.
# Usage: reference/publish.sh [--dry-run] [--image <local-image>]
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
lock=$dir/reference.lock
local_image=catboost-reference:v1.2.10
dry_run=0

usage() { echo "usage: publish.sh [--dry-run] [--image <local-image>]" >&2; exit 2; }
fail() { echo "publish: $*" >&2; exit 1; }

while (( $# > 0 )); do
    case $1 in
        --dry-run) dry_run=1; shift ;;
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
