# Local-Cloud Unit Tests

- `controller.test.mts`:验证零求助,无次数上限,同 issue 复用与新 issue 隔离,增量 evidence,Local 工具权限,独占 consultation,显式 handoff,失败 cleanup,usage 和共同 deadline.
- `contract.test.mts`:验证请求与报告的 Schema,node/path boundary,长消息接受,文件名边界与超过原 publication 配额的接受行为,以及可信交接事件.
- `specialist.test.mts`:验证 Cloud 四个只读工具与 `submit_help`,隐藏工具拒绝,独立 batch,发布失败重试与阶段交接.
- `artifacts.test.mts`:验证真实 task node 路由接口,多 node 发布,精确 bytes/hash receipts,取消和错误 cleanup.
- `entry.test.mts`:验证真实 LC entry 的 Flash model,thinking,独立 specialist extension 与持续 RPC transport 配置.

Tests 不调用模型.真实 Pi 与 MCP 边界见 `tests/integration/agents/lc/`,task container 文件边界见 `tests/integration/agents/mcp/`.

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/lc/*.test.mts
```
