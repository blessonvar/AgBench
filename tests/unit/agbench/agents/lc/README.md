# Local-Cloud Unit Tests

- `controller.test.mts`:验证首轮工具开放与零 Cloud 完成,各类 `length` 的强制 review,failed command/semantic check 触发,
  review 后同批工具拒绝,`agent_end` 后交付,截断工具的审计与移除,review failure/取消终止,metadata 与 usage,原 deadline 保持.
  同时覆盖手动咨询无次数上限,同 task 会话复用与失败 session 重建,current issue/latest consultation IDs 校验,
  角色权限,独占 consultation,显式 handoff 和 failure cleanup.
- `contract.test.mts`:验证 question-only 请求与可选字段默认值,无虚构 evidence 的纯澄清跟进,请求与报告的 Schema,node/path boundary,长消息接受,文件名边界与超过原 publication 配额的接受行为,以及可信交接事件.
- `specialist.test.mts`:验证 Cloud 四个只读工具与 `submit_help`,隐藏工具拒绝,独立 batch,发布失败重试与阶段交接.
- `artifacts.test.mts`:验证真实 task node 路由接口,多 node 发布,精确 bytes/hash receipts,取消和错误 cleanup.
- `checks.test.mts`:验证真实 runtime config 的 node/command/timeout 路由,实际 MCP error/output 保留,
  exit-zero 不推断语义正确性,无效输入与 response 拒绝,transport failure,取消传播和 connection cleanup.
- `entry.test.mts`:验证真实 LC entry 的 Flash model,thinking,独立 specialist extension 与持续 RPC transport 配置.

Tests 不调用模型.真实 Pi 与 MCP 边界见 `tests/integration/agents/lc/`,task container 文件边界见 `tests/integration/agents/mcp/`.

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/lc/*.test.mts
```

`controller.test.mts` 还验证使用 Cloud 前后均可直接结束,会话清理,以及 review/compaction 双完成等待.
`specialist.test.mts` 验证多轮咨询独立 handoff,不要求最终批准.