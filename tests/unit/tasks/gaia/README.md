# GAIA Workload Unit Tests

- `test_applicants.py`:验证 PDF qualification parsing,exactly-one-missing counting 的规则边界,
  degree bullet 合并语义与 programming language exact match.
- `test_preflight.py`:验证四个 workload input hash 拒绝,Audio probe/decode 错误传播与无 ASR boundary.
- `test_prize_boxes.py`:验证允许空盒的 maximin 为 12 coins,每盒下界 1/2 时分别为 14/16,
  并检查经用户确认的 instruction/GT revision.

Python parser Tests 在缺少对应 workload dependencies 时显式 skip.完整输入验证和运行命令见
[`tests/integration/workloads/gaia/`](../../../integration/workloads/gaia/README.md).

Task fixtures 使用 `tasks/agtasks/` 的稳定 ID.原声明/Dockerfile 的 evidence 通过导入记录中的原文校验,适配后的打包文件另有严格差异检查.
