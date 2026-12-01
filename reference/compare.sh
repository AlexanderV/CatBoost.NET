#!/usr/bin/env bash
# Compares the reference build with the official release CLI (see compare/compare.py),
# writes compare/report.md and records the result in reference.lock.
# Usage: reference/compare.sh
set -euo pipefail

dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
image=catboost-reference:v1.2.10
cache=${CATBOOST_REFERENCE_CACHE:-${XDG_CACHE_HOME:-$HOME/.cache}/catboost-reference}

(( $# == 0 )) || { echo "usage: compare.sh" >&2; exit 2; }

image_id=$(docker image inspect --format '{{.Id}}' "$image")
locked_id=$(python3 -I "$dir/lock.py" --lock "$dir/reference.lock" get image.image_id)
if [[ $image_id != "$locked_id" ]]; then
    echo "compare: image ID mismatch: expected $locked_id (reference.lock), actual $image_id; run build.sh" >&2
    exit 2
fi

release() { python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["release"][sys.argv[2]])' "$dir/compare/cases.json" "$1"; }
asset=$(release asset)
url=$(release url)
expected_sha256=$(release sha256)

mkdir -p "$cache"
if [[ ! -f $cache/$asset ]]; then
    curl --fail --silent --show-error --location --output "$cache/$asset.part" "$url"
    mv "$cache/$asset.part" "$cache/$asset"
fi
actual_sha256=$(sha256sum "$cache/$asset" | cut -d ' ' -f 1)
if [[ $actual_sha256 != "$expected_sha256" ]]; then
    echo "compare: SHA-256 mismatch for $cache/$asset: expected $expected_sha256, actual $actual_sha256" >&2
    exit 2
fi
chmod +x "$cache/$asset"

work=$(mktemp -d "$cache/compare.XXXXXX")
trap 'rm -rf "$work"' EXIT

status=0
docker run --rm --network none --user "$(id -u):$(id -g)" \
    --volume "$dir/compare:/compare:ro" \
    --volume "$cache/$asset:/release/catboost:ro" \
    --volume "$work:/out" \
    "$image" python3 -I -B /compare/compare.py \
        --cases /compare/cases.json \
        --release /release/catboost \
        --reference /usr/local/bin/catboost \
        --data /opt/catboost-reference/src/catboost/pytest/data \
        --work /out/runs \
        --image-id "$image_id" \
        --report /out/report.md \
        --result /out/result.json || status=$?

# 0 and 1 are comparison verdicts; anything else means there is no verdict to record.
(( status <= 1 )) && [[ -f $work/result.json ]] || exit 2

cp "$work/report.md" "$dir/compare/report.md"
python3 -I "$dir/lock.py" --lock "$dir/reference.lock" comparison --result "$work/result.json"
echo "report: $dir/compare/report.md"
exit "$status"
