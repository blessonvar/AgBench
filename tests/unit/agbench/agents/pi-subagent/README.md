# Architecture Controller Tests

- `coordinator.test.mts`:验证 CL Cloud 只读权限,阶段串行 admission,持续 executor 复用,
  文件引用 handoff,缺少或非法报告,阻塞状态,usage,取消,共同 deadline 和最终 cleanup.
- `architecture-copy.test.mts`:验证 CL/LC 独立入口,复制架构后加载自己的 controller/prompts,
  以及隔离 launcher 拒绝未声明角色.

CL Executor protocol 位于 `../cl/`,LC controller 与 specialist Tests 位于 `../lc/`,持续 process transport 位于 `../../runtime/pi/`.
Tests 不调用模型或 Docker,不使用 benchmark private Verifier.

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/pi-subagent/*.test.mts
```
