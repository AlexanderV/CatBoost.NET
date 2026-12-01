#!/usr/bin/env bash
# Fails unless the actual commit equals the expected one.
# Usage: check-sha.sh <what> <expected-sha> <actual-sha>
set -euo pipefail

what=$1
expected=$2
actual=${3:-}

if [[ "$actual" != "$expected" ]]; then
    echo "catboost-reference: $what commit mismatch: expected $expected, actual ${actual:-<none>}" >&2
    exit 1
fi
