# Verifier Tests

`test.sh` 保留 upstream normalized exact-match boundary.`expected_answer.txt` 按用户确认的
empty-box contract 从 `16000` 修正为 `12000`,只在 Agent execution 后注入.
Maximin 枚举回归位于 `tests/unit/workloads/gaia/test_prize_boxes.py`,不改变历史 reward.
