# Offline Verifier Cache Regression

2026-09-09 在 MSI 使用 `effbench/tua-110-rotate-macintosh-video:dev`,固定 image ID:

`sha256:5cff97b261c46e076baef570abf1f8aa0daf385c61ca8f58afce1407c1fbc2d5`

原 reference validation kind 为 `input_edit_reference_to_verifier`.测试不调用 Pi/LLM,不改原评分;
gold 复制不证明实际任务求解.完整 task/runtime hashes 和 case evidence 见
[Task Result](task-result.json),MSI/AOC 原始日志位于
`results/verifier-cache-20260909/tua/110-rotate-macintosh-video/`.

| Case | Expected | Observed |
| --- | --- | --- |
| Fresh unsolved baseline | reward=0 | passed |
| Three fresh original references | reward=1 each | 3/3 passed |
| Missing private cache | nonzero exit,no reward | passed |
| Corrupt private cache | nonzero exit,no reward | passed |

Reference 阶段无 private tests,可用 bridge;结束后 disconnect bridge,再注入 tests.
Verifier 阶段无外网,每容器 2 CPU/4 GiB,no additional swap.缓存负例也清除前次
positive 的旧 reward.所有临时容器正常清理,无 OOM.该修订只更新 Host 私有 tests,
无需重建未改动的 workload image;旧历史实验和 rewards 不变.
