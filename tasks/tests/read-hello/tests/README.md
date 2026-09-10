# Read Hello Verifier Tests

- `test.sh`:运行 standard-library Verifier,并根据 result 写入 Harbor reward.
- `test_output.py`:可直接执行或由 pytest 收集,比较 agent final response 与 private ground truth,只忽略结尾的 line endings.
- `ground-truth.txt`:Verifier-only expected response.
