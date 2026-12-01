#!/usr/bin/env bash
# Builds the CatBoost reference image and records it in reference.lock.
# Usage: reference/build.sh [--ref <git-ref>] [--no-cache] [--jobs <n>]
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
image=catboost-reference:v1.2.10

# 8 jobs at most: the recorded memory measurement was taken at that level.
jobs=$(nproc)
(( jobs > 8 )) && jobs=8
ref=
no_cache=0

usage() {
    echo "usage: build.sh [--ref <git-ref>] [--no-cache] [--jobs <n>]" >&2
    exit 2
}

while (( $# > 0 )); do
    case $1 in
        --ref) [[ -n ${2:-} ]] || usage; ref=$2; shift 2 ;;
        --jobs) [[ ${2:-} =~ ^[1-9][0-9]*$ ]] || usage; jobs=$2; shift 2 ;;
        --no-cache) no_cache=1; shift ;;
        *) usage ;;
    esac
done

arguments=(--platform linux/amd64 --provenance=false --progress=plain --build-arg "JOBS=$jobs" --tag "$image")
[[ -n $ref ]] && arguments+=(--build-arg "CATBOOST_REF=$ref")
(( no_cache )) && arguments+=(--no-cache)

SECONDS=0
docker build "${arguments[@]}" "$dir"
wall_seconds=$SECONDS

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

docker run --rm --network none "$image" /opt/catboost-reference/describe.sh > "$work/description.json"
image_id=$(docker image inspect --format '{{.Id}}' "$image")
size_bytes=$(docker image inspect --format '{{.Size}}' "$image")
unpacked_bytes=$(docker run --rm --network none "$image" du -sxb / | cut -f 1)

write=(--description "$work/description.json" --image-id "$image_id"
       --size-bytes "$size_bytes" --unpacked-bytes "$unpacked_bytes")
# The wall time is meaningful only for a build with an empty cache.
(( no_cache )) && write+=(--wall-seconds "$wall_seconds")

python3 -I "$dir/lock.py" --lock "$dir/reference.lock" write "${write[@]}"

echo "image: $image"
echo "image id: $image_id"
echo "docker build seconds: $wall_seconds"
echo "recorded in $dir/reference.lock"
