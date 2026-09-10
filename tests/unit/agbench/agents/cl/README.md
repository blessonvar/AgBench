# CL Unit Tests

本目录验证 Cloud Planner 与持续 Local Executor 的阶段协议和执行权限,不调用模型.

## Quick Start

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/cl/*.test.mts
```

- `protocol.test.mts`: assignment/report 的 exact fields,compact limits,显式 node/path references,
  private Verifier 路径拒绝与仅接收可信 tool result marker 的边界;模型 Schema 简化后仍严格执行字符串长度上限.
- `executor.test.mts`: 七个环境工具加 `report_stage` 的权限,禁止递归,完整阶段交接,
  下一阶段 guard 重置与混合 report batch 在任何副作用前整体拒绝.

真实 Pi provider request 数量,tool result persistence 和持续 session 复用由 Integration Tests 验证.
