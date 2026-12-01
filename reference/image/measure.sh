#!/usr/bin/env bash
# Runs a build step and records its wall time and peak memory.
# Usage: measure.sh <step> <output-dir> <command...>
#
# Method (cgroup v2 of the build step):
#   peak_cgroup_bytes        memory.peak: kernel high-water mark, page cache included
#   peak_anon_bytes_sampled  largest "anon" of memory.stat, sampled every second
#   peak_swap_bytes_sampled  largest memory.swap.current, sampled every second
set -euo pipefail

step=$1
output_dir=$2
shift 2
cgroup=/sys/fs/cgroup
mkdir -p "$output_dir"

if [[ ! -r $cgroup/memory.peak ]]; then
    echo "catboost-reference: $cgroup/memory.peak is not readable; cgroup v2 is required" >&2
    exit 1
fi

samples=$(mktemp)
(
    peak_anon=0
    peak_swap=0
    while true; do
        anon=$(awk '$1 == "anon" { print $2 }' "$cgroup/memory.stat")
        swap=$(cat "$cgroup/memory.swap.current" 2>/dev/null || echo 0)
        (( anon > peak_anon )) && peak_anon=$anon
        (( swap > peak_swap )) && peak_swap=$swap
        echo "$peak_anon $peak_swap" > "$samples.tmp"
        mv "$samples.tmp" "$samples"
        sleep 1
    done
) &
sampler=$!

start=$(date +%s)
status=0
"$@" || status=$?
end=$(date +%s)

kill "$sampler"
wait "$sampler" 2>/dev/null || true
read -r peak_anon peak_swap < "$samples"
oom_kills=$(awk '$1 == "oom_kill" { print $2 }' "$cgroup/memory.events")

echo "catboost-reference: step=$step seconds=$((end - start)) peak_cgroup_bytes=$(cat $cgroup/memory.peak)" \
     "peak_anon_bytes_sampled=$peak_anon peak_swap_bytes_sampled=$peak_swap oom_kills=$oom_kills exit=$status"
(( status == 0 )) || exit "$status"

cat > "$output_dir/$step.json" <<JSON
{
  "seconds": $((end - start)),
  "peak_cgroup_bytes": $(cat $cgroup/memory.peak),
  "peak_anon_bytes_sampled": $peak_anon,
  "peak_swap_bytes_sampled": $peak_swap,
  "oom_kills": $oom_kills,
  "host_cpus": $(nproc),
  "host_memory_bytes": $(awk '$1 == "MemTotal:" { print $2 * 1024 }' /proc/meminfo),
  "host_swap_bytes": $(awk '$1 == "SwapTotal:" { print $2 * 1024 }' /proc/meminfo)
}
JSON
