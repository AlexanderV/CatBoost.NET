#!/usr/bin/env bash
# Builds the instrumented reference image from the reference image and
# instrumented/upstream.patch, without network, and records it in reference.lock.
# Usage: reference/build-instrumented.sh [--jobs <n>] [--no-cache]
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
base=catboost-reference:v1.2.10
image=catboost-reference-instrumented:v1.2.10

jobs=$(nproc)
(( jobs > 8 )) && jobs=8
no_cache=0

usage() {
    echo "usage: build-instrumented.sh [--jobs <n>] [--no-cache]" >&2
    exit 2
}

while (( $# > 0 )); do
    case $1 in
        --jobs) [[ ${2:-} =~ ^[1-9][0-9]*$ ]] || usage; jobs=$2; shift 2 ;;
        --no-cache) no_cache=1; shift ;;
        *) usage ;;
    esac
done

# The reference image must be the recorded one: it is what the patch is applied to.
base_id=$(docker image inspect --format '{{.Id}}' "$base") || exit 2
locked_id=$(python3 -I "$dir/lock.py" --lock "$dir/reference.lock" get image.image_id) || exit 2
if [[ $base_id != "$locked_id" ]]; then
    echo "build-instrumented: image ID mismatch: expected $locked_id (reference.lock), actual $base_id" >&2
    exit 2
fi

arguments=(--platform linux/amd64 --provenance=false --progress=plain --network none
           --build-arg "REFERENCE_IMAGE=$base" --build-arg "JOBS=$jobs" --tag "$image")
(( no_cache )) && arguments+=(--no-cache)
docker build "${arguments[@]}" "$dir/instrumented"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
docker run --rm --network none "$image" /opt/catboost-reference/describe.sh > "$work/description.json"
image_id=$(docker image inspect --format '{{.Id}}' "$image")

python3 -I "$dir/lock.py" --lock "$dir/reference.lock" instrumented \
    --description "$work/description.json" --image-id "$image_id" \
    --base-image-id "$base_id" --patch "$dir/instrumented/upstream.patch"

echo "image: $image"
echo "image id: $image_id"
