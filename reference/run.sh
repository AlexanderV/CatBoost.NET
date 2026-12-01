#!/usr/bin/env bash
# Runs test descriptions twice with the reference image and writes golden fixtures
# to tests/TestData (see runner/runner.py).
# Usage: reference/run.sh [--image <image-reference>] [<description.json>...]
# Without descriptions runs all of reference/cases. With --image, runs another
# build and only compares its results with the committed fixtures.
# Exit code: 0 success, 1 unacceptable reference results, 2 the run could not be done.
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
fixtures=$(dirname "$dir")/tests/TestData
cache=${CATBOOST_REFERENCE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/catboost-reference}
image=catboost-reference:v1.2.10
other_image=0

usage() {
    echo "usage: run.sh [--image <ref>] [<description.json>...]" >&2
    exit 2
}

descriptions=()
while (( $# > 0 )); do
    case $1 in
        --image) [[ -n ${2:-} ]] || usage; image=$2; other_image=1; shift 2 ;;
        -*) usage ;;
        *) descriptions+=("$1"); shift ;;
    esac
done
if (( ${#descriptions[@]} == 0 )); then
    descriptions=("$dir"/cases/*.json)
fi

image_id=$(docker image inspect --format '{{.Id}}' "$image") || exit 2
if (( ! other_image )); then
    locked_id=$(python3 -I "$dir/lock.py" --lock "$dir/reference.lock" get image.image_id) || exit 2
    if [[ $image_id != "$locked_id" ]]; then
        echo "run: image ID mismatch: expected $locked_id (reference.lock), actual $image_id" >&2
        exit 2
    fi
fi

mkdir -p "$cache"
work=$(mktemp -d "$cache/run.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/cases" "$work/first" "$work/second"

names=()
for description in "${descriptions[@]}"; do
    name=$(basename "$description")
    [[ -f $description ]] || { echo "run: no such description: $description" >&2; exit 2; }
    [[ ! -e $work/cases/$name ]] || { echo "run: two descriptions are named $name" >&2; exit 2; }
    cp -- "$description" "$work/cases/$name"
    names+=("/cases/$name")
done

# describe.sh reads the upstream git checkout, so it runs as the image's own user.
docker run --rm --network none "$image_id" /opt/catboost-reference/describe.sh > "$work/environment.json" || exit 2

# Two independent runs: separate containers, nothing shared but the inputs.
for run in first second; do
    echo "== $run run"
    docker run --rm --network none --user "$(id -u):$(id -g)" \
        --volume "$dir/runner:/reference/runner:ro" \
        --volume "$dir/compare:/reference/compare:ro" \
        --volume "$work/cases:/cases:ro" \
        --volume "$work/environment.json:/environment.json:ro" \
        --volume "$work/$run:/out" \
        "$image_id" python3 -I -B /reference/runner/runner.py run \
            --data /opt/catboost-reference/src \
            --catboost /usr/local/bin/catboost \
            --environment /environment.json \
            --image-id "$image_id" \
            --output /out \
            "${names[@]}"
done

if (( other_image )); then
    python3 -I -B "$dir/runner/runner.py" check \
        --first "$work/first" --second "$work/second" --committed "$fixtures"
else
    python3 -I -B "$dir/runner/runner.py" publish \
        --first "$work/first" --second "$work/second" --target "$fixtures" --lock "$dir/reference.lock"
fi
