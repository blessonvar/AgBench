#!/bin/sh
set -u

log_dir=${AGBENCH_VERIFIER_LOG_DIR:-/logs/verifier}
reward_path="$log_dir/reward.txt"

mkdir -p "$log_dir"

if python3 -m pytest /tests/test_outputs.py -rA -v; then
    printf '1\n' > "$reward_path"
    exit 0
fi

printf '0\n' > "$reward_path"
exit 1

