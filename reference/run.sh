#!/usr/bin/env bash
# Runs test descriptions twice with the reference image and writes golden fixtures
# to tests/TestData (see runner/runner.py). Descriptions with "dump": true are also
# trained twice with the instrumented image, which adds their dumps.
# Usage: reference/run.sh [--image <image-reference> | --dump <directory>] [<description.json>...]
# Without descriptions runs all of reference/cases. With --image, runs another
# build and only compares its results with the committed fixtures. With --dump,
# dumps every selected case expected to succeed into <directory> outside the
# repository and leaves tests/TestData alone.
# Exit code: 0 success, 1 unacceptable reference results, 2 the run could not be done.
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
fixtures=$(dirname "$dir")/tests/TestData
cache=${CATBOOST_REFERENCE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/catboost-reference}
image=catboost-reference:v1.2.10
instrumented_image=catboost-reference-instrumented:v1.2.10
other_image=0
dump_to=

usage() {
    echo "usage: run.sh [--image <ref> | --dump <directory>] [<description.json>...]" >&2
    exit 2
}

descriptions=()
while (( $# > 0 )); do
    case $1 in
        --image) [[ -n ${2:-} ]] || usage; image=$2; other_image=1; shift 2 ;;
        --dump) [[ -n ${2:-} ]] || usage; dump_to=$2; shift 2 ;;
        -*) usage ;;
        *) descriptions+=("$1"); shift ;;
    esac
done
if (( ${#descriptions[@]} == 0 )); then
    descriptions=("$dir"/cases/*.json)
fi
dump_all=()
target=$fixtures
if [[ -n $dump_to ]]; then
    (( ! other_image )) || usage
    target=$(realpath -m -- "$dump_to")
    repository=$(realpath -- "$(dirname "$dir")")
    if [[ $target/ == "$repository"/* ]]; then
        echo "run: --dump needs a directory outside the repository, got $target" >&2
        exit 2
    fi
    dump_all=(--dump-all)
fi

image_id=$(docker image inspect --format '{{.Id}}' "$image") || exit 2
if (( ! other_image )); then
    locked_id=$(python3 -I "$dir/lock.py" --lock "$dir/reference.lock" get image.image_id) || exit 2
    if [[ $image_id != "$locked_id" ]]; then
        echo "run: image ID mismatch: expected $locked_id (reference.lock), actual $image_id" >&2
        exit 2
    fi
fi

# The dumps need the instrumented image: checked before anything runs.
dumped=
if (( ! other_image )); then
    dumped=$(python3 -I -B "$dir/runner/runner.py" dumped "${dump_all[@]}" "${descriptions[@]}") || exit 2
fi
if [[ -n $dumped ]]; then
    instrumented_id=$(docker image inspect --format '{{.Id}}' "$instrumented_image") || exit 2
    locked_id=$(python3 -I "$dir/lock.py" --lock "$dir/reference.lock" get instrumented.instrumented_image_id) || {
        echo "run: reference.lock records no instrumented image; run build-instrumented.sh" >&2
        exit 2
    }
    if [[ $instrumented_id != "$locked_id" ]]; then
        echo "run: instrumented image ID mismatch: expected $locked_id (reference.lock), actual $instrumented_id" >&2
        exit 2
    fi
    locked_patch=$(python3 -I "$dir/lock.py" --lock "$dir/reference.lock" get instrumented.instrumented_patch_sha256) ||
        exit 2
    patch=$(sha256sum "$dir/instrumented/upstream.patch" | cut -d ' ' -f 1)
    if [[ $patch != "$locked_patch" ]]; then
        echo "run: upstream.patch changed: expected $locked_patch (reference.lock), actual $patch;" \
            "run build-instrumented.sh" >&2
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

# in_container <image ID> <command> <results directory name> <environment file name>
in_container() {
    docker run --rm --network none --user "$(id -u):$(id -g)" \
        --volume "$dir/runner:/reference/runner:ro" \
        --volume "$dir/compare:/reference/compare:ro" \
        --volume "$work/cases:/cases:ro" \
        --volume "$work/$4:/environment.json:ro" \
        --volume "$work/$3:/out" \
        "$1" python3 -I -B /reference/runner/runner.py "$2" \
            --data /opt/catboost-reference/src \
            --catboost /usr/local/bin/catboost \
            --environment /environment.json \
            --image-id "$1" \
            --output /out \
            "${dump_all[@]}" \
            "${names[@]}"
}

# describe.sh reads the upstream git checkout, so it runs as the image's own user.
docker run --rm --network none "$image_id" /opt/catboost-reference/describe.sh > "$work/environment.json" || exit 2

# Two independent runs: separate containers, nothing shared but the inputs.
for run in first second; do
    echo "== $run run"
    in_container "$image_id" run "$run" environment.json
done

dumps=()
if [[ -n $dumped ]]; then
    docker run --rm --network none "$instrumented_id" /opt/catboost-reference/describe.sh \
        > "$work/instrumented.json" || exit 2
    for run in first second; do
        echo "== $run dump"
        mkdir "$work/$run-dump"
        in_container "$instrumented_id" dump "$run-dump" instrumented.json
    done
    dumps=(--first-dump "$work/first-dump" --second-dump "$work/second-dump")
fi

if (( other_image )); then
    python3 -I -B "$dir/runner/runner.py" check \
        --first "$work/first" --second "$work/second" --committed "$fixtures"
else
    python3 -I -B "$dir/runner/runner.py" publish \
        --first "$work/first" --second "$work/second" --target "$target" --lock "$dir/reference.lock" "${dumps[@]}"
fi
