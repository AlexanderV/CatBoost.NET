#!/usr/bin/env bash
# Refuses to run on a host without AVX2 and FMA. CatBoost selects its SIMD code
# path at run time, so requiring both makes every host execute the same path.
set -euo pipefail

flags=" $(sed -n -E '/^flags[[:space:]]*:/{s/^[^:]*://p;q}' /proc/cpuinfo) "
missing=()
for flag in avx2 fma; do
    [[ $flags == *" $flag "* ]] || missing+=("$flag")
done

if (( ${#missing[@]} > 0 )); then
    echo "catboost-reference: host CPU lacks required flag(s): ${missing[*]}" >&2
    exit 1
fi

exec "$@"
