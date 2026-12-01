#!/usr/bin/env bash
# Checks that reference.lock matches what the reference image reports about itself.
# Usage: reference/verify.sh [--image <image-reference>]
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
image=catboost-reference:v1.2.10

while (( $# > 0 )); do
    case $1 in
        --image) [[ -n ${2:-} ]] || { echo "usage: verify.sh [--image <ref>]" >&2; exit 2; }; image=$2; shift 2 ;;
        *) echo "usage: verify.sh [--image <ref>]" >&2; exit 2 ;;
    esac
done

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

python3 -I "$dir/lock.py" --lock "$dir/reference.lock" verify "${arguments[@]}"

echo "reference.lock matches $image ($image_id)"
