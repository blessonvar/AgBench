#!/bin/sh
set -u

tests_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
log_dir=${AGBENCH_VERIFIER_LOG_DIR:-/logs/verifier}
reward_path="$log_dir/reward.txt"

mkdir -p "$log_dir"

if python3 "$tests_dir/test_output.py"; then
    printf '1\n' > "$reward_path"
    exit 0
fi

printf '0\n' > "$reward_path"
exit 1
