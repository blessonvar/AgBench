# Cloud Planner And Local Executor

`parent.md` 供 Cloud 使用,`worker.md` 和 `child.md` 供同一个持续 Local session 使用.
入口分别为 `../controller.ts:registerCloudLocal` 和 `../executor.ts`.
完整 Schema 由 [contract.ts](../contract.ts) 定义.

## Stage Handoff

Cloud 先用只读工具理解任务,再以 `execute_local` 下发完整阶段:

```json
{
  "goal": "读取输入并生成转换结果",
  "input_refs": [{"node": "workspace", "path": "/workspace/input.csv"}],
  "instructions": "复用已有脚本,保留原始输入",
  "output_contract": "只修改 /workspace/output.json,检查字段和行数,将检查结果写入 /workspace/check.log"
}
```

Local 连续执行本阶段的操作,把产物和详细 evidence 留在 task files,然后单独调用 `report_stage`:

```json
{
  "status": "completed",
  "summary": "转换和行数检查已完成",
  "artifacts": [{"node": "workspace", "path": "/workspace/output.json"}],
  "evidence": [{"node": "workspace", "path": "/workspace/check.log"}],
  "unresolved": []
}
```

可用状态为 `completed`,`blocked`,`needs_decision`,都表示把控制权交回 Cloud.
`completed` 只说明当前阶段;阻塞也可以正常交接,不会被当作 task success.
没有产物的观察阶段允许空 refs.Refs 验证 node 和 absolute POSIX path,不保证文件存在或内容正确.
Cloud 可按需 `read` 原始产物或 evidence,合并新问题后继续同一 Local session.

## Invariants

Cloud 只有 `read/ls/find/grep/execute_local`;Local 只有七个环境工具和 `report_stage`.
`report_stage` 必须是本轮唯一 tool call.混合 batch 在执行任何环境工具前拒绝,让 Local 分开操作和交接.
成功报告使用 Pi 原生停止机制,保留 report tool result 和上下文;下一阶段从同一 session 继续.
Controller 等到 `agent_settled`(包含必要的 auto-compaction)后才结束 `execute_local`.
缺少报告,非法 marker 或 process failure 不会通过解析普通 assistant 文本伪装成成功.

整个 attempt 共用 deadline,不设累计 token 阈值,不允许递归委派或并行 Local stages.
报告长度限制用于保持交接紧凑,详细内容应存入文件.禁止访问 private Verifier 或 ground truth.
测量同时保留一个稳定 child identity 和各阶段的 parent tool call 关联.
