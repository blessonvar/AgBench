# Read Hello Two Node Subagents Verifier Tests

- `test.sh`:运行 standard-library Verifier,并根据 result 写入 Harbor reward.
- `test_output.py`:可直接执行或由 pytest 收集,比较 ordered two-node response 与 private ground truth.
- `ground-truth.txt`:Verifier-only expected ordered response.
