# Local Executor And Cloud Specialist

`parent.md` 供持续 Local Executor 使用,`specialist.md` 和 `child.md` 供按需 Cloud Specialist 使用.
入口为 `../controller.ts:registerLocalCloud` 和 `../specialist.ts:registerCloudSpecialist`.
请求,报告和 artifact Schema 以 [contract.ts](../contract.ts) 为准.

## Consultation

Local 保留任务所有权,按明确子问题调用 `consult_cloud`,无须先发生失败:

```json
{
  "reason": "difficult_problem",
  "goal": "Find a minimal parser fix for the supplied input",
  "input_refs": [{"node": "workspace", "path": "/workspace/parser.py"}],
  "observations": ["Quoted delimiters are currently split into separate fields"],
  "constraints": "Preserve the public API and input files",
  "output_contract": "Provide a patch and checks that Local can run"
}
```

`reason` 支持 `difficult_problem|repeated_failure|conflicting_evidence|no_progress|unresolved_decision`.
Cloud 使用 `read/ls/find/grep` 获取增量 evidence.同一 issue 的追问提供
`follow_up: {issue_id,previous_consultation,actions_taken,new_evidence}`,复用已有 context.
独立问题省略 `follow_up`,关闭旧 session 并启动新 session.只保留当前 issue 的 session,
已关闭问题不能用旧 ID 继续;可将必要 evidence 作为新问题提交.

不设 consultation 次数上限,也不提供次数上限配置.允许零求助;每次咨询串行执行且共用 deadline.
追问必须有实际动作与新 evidence,不能通过机械重复请求推进.Local 和 Cloud 不允许递归委派.
结构校验不证明 reason 或 evidence 的真实性,仍需轨迹审计和实际检查.

## Artifact Handoff

Cloud 单独调用 `submit_help`:

```json
{
  "status": "proposal_ready",
  "summary": "A focused parser patch is ready for Local to apply and check",
  "artifacts": [{"node": "workspace", "name": "parser.patch", "content": "Candidate patch contents"}],
  "evidence": [{"node": "workspace", "path": "/workspace/parser.py"}],
  "next_actions": ["Inspect and apply the patch, then run the parser checks"],
  "unresolved": []
}
```

`submit_help` 通过内部 MCP publisher 创建独立协作目录,返回
`{status,summary,artifacts,evidence,next_actions,unresolved}`.Controller 收到有效报告后结束 `consult_cloud`,
在返回给 Local 的报告上加入 `issue_id` 和 `consultation_id`.
每个 artifact 包含 `{node,path,name,bytes,sha256}`;`path` 是 task node 内真实 absolute path.
Local 通过同一 node 的 task tools 读取或应用文件,无须重新生成内容.名字是受限 ASCII basename,
发布目标由 MCP 分配,Cloud 不能借此选择任意输出路径.

状态为 `proposal_ready`,`needs_evidence`,`blocked`,都表示把控制权交回 Local.
`proposal_ready` 不证明方案正确;缺失 evidence 由 Local 收集,修改与检查也由 Local 执行.
`submit_help` 必须是本轮唯一 tool call,混合 batch 在工具执行前拒绝.发布失败不能成为有效交接;Cloud 可先修正错误再提交.没有有效报告就停止或 process failure 会关闭 issue,需要以新 issue 重试.
不通过普通 assistant 文本推断成功,不将 private Verifier 作为求助输入.

## Measurement

记录 issue/consultation IDs,child identity,每次求助关联的 events 和 Local/Cloud usage.
同一 issue 的多个 consultation 共用 child identity,新 issue 使用新 identity.
文件与 session 生命周期分开,artifact 在本次 attempt 内可用;container 清理后只保留 events 中的原始提交及发布记录.
公共预算与解释边界见 [Four Organizations](../../../docs/AGENT-ORGANIZATIONS.md).
