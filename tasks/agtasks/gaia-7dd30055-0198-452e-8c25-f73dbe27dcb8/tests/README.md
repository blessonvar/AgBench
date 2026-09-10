# Verifier Tests

`test.sh` 保留 upstream normalized exact-match boundary.`expected_answer.txt` 按用户确认从
`1.456` 修正为题面 nearest-picometer 要求的 `1.46`,只在 Agent execution 后注入.
独立距离计算和 negative input Tests 位于 `tests/integration/workloads/gaia/`,不放进私有 Verifier.
