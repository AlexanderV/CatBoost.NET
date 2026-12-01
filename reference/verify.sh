#!/usr/bin/env bash
# Checks that reference.lock matches what the reference image reports about itself.
# With --instrumented checks the instrumented image and that upstream.patch is the
# one it was built from.
# Usage: reference/verify.sh [--instrumented] [--image <image-reference>]
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
image=
instrumented=0

usage() { echo "usage: verify.sh [--instrumented] [--image <ref>]" >&2; exit 2; }

while (( $# > 0 )); do
    case $1 in
        --image) [[ -n ${2:-} ]] || usage; image=$2; shift 2 ;;
        --instrumented) instrumented=1; shift ;;
        *) usage ;;
    esac
done
if [[ -z $image ]]; then
    image=catboost-reference:v1.2.10
    (( instrumented )) && image=catboost-reference-instrumented:v1.2.10
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

image_id=$(docker image inspect --format '{{.Id}}' "$image")
docker run --rm --network none "$image" /opt/catboost-reference/describe.sh > "$work/description.json"
docker run --rm --network none "$image" catboost --version > "$work/version.txt"

arguments=(--description "$work/description.json" --image-id "$image_id" --version-output "$work/version.txt")
repo_digests=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image")
for repo_digest in $repo_digests; do
    arguments+=(--repo-digest "$repo_digest")
done
if (( instrumented )); then
    patch_sha=$(docker run --rm --network none "$image" sha256sum /opt/catboost-reference/instrumented/upstream.patch |
        cut -d ' ' -f 1)
    arguments+=(--instrumented --patch "$dir/instrumented/upstream.patch" --image-patch-sha256 "$patch_sha")
fi

python3 -I "$dir/lock.py" --lock "$dir/reference.lock" verify "${arguments[@]}"

echo "reference.lock matches $image ($image_id)"
