# Local Executor And Cloud Consultant

`parent.md` 供持续 Local Executor 使用,`specialist.md` 和 `child.md` 供按需 Cloud Consultant 使用.
入口为 `../controller.ts:registerLocalCloud` 和 `../specialist.ts:registerCloudSpecialist`.
咨询,检查报告和 artifact Schema 以 [contract.ts](../contract.ts) 为准,执行检查的 Schema 见 [checks.ts](../checks.ts).

## Consultation

Local 保留任务所有权,自主决定何时请求规划,诊断,证据解释或方案比较等 reasoning assistance.
Prompt 鼓励在方案选择,证据含义或失败原因不确定时优先咨询,而非继续试探;常规且依据充分的步骤仍可独立执行.
Local 可以先提取文字或观察,再请 Cloud 解释,不应仅因 Cloud 缺少执行或图像查看能力而排除咨询.
咨询可以发生在执行困难步骤前,无须先发生失败.请求只要求 `question`:

```json
{
  "question": "How should I fix quoted delimiters without changing the parser's public API?",
  "context": "Quoted delimiters are currently split into separate fields. Please explain a minimal fix and checks I can run.",
  "input_refs": [{"node": "workspace", "path": "/workspace/parser.py"}]
}
```

`context` 和 `input_refs` 可省略,分别规范化为空字符串和空数组;提供的引用仍校验 node/path boundary.
Cloud 使用 `read/ls/find/grep` 按需调查.同一 issue 的追问提供
`follow_up: {issue_id,previous_consultation}`,复用已有 context,必须引用当前 issue 和最新 consultation.
纯澄清式追问无需先执行 Local 动作或提供新 evidence;如有实际新观察,放入 `context`.
独立问题同样复用 task conversation,可省略 `follow_up`.失败关闭的 session 不能用旧 ID 继续.

不设 consultation 次数上限;没有强制 review 触发条件时可零次求助.每次咨询串行执行且共用 deadline.
Local 评估回复,继续本地执行并检查结果.Local 和 Cloud 不允许递归委派.
请求内容的真实性及咨询的实际效果仍需轨迹审计和任务检查.

## Mandatory Review

`review-v7` 从第一轮开放 task tools,`consult_cloud`,`run_check` 和 `report_check`,无初始决策 gate.
`run_check({node,command,timeout?})` 在指定 task node 通过现有 MCP `bash` 执行检查,
MCP 返回 `isError` 时自动请求 review,并将实际 output 与 review 一起返回.
`report_check({status,summary,input_refs?})` 记录 Local 的检查判断;`status: failed` 自动请求 review.
Prompt 要求把失败约束编码为 assertions 或 nonzero exits,并在 exit-zero output 或 metrics 违反要求时显式报告.
普通 `bash` 用于探索和准备,其错误不自动分类为检查失败.`run_check` 的 transport failure 或 cancellation
不是已完成的 check;`passed` 也不证明语义正确.未显式报告的语义失败不会保证被 runtime 识别.

所有 Local assistant `stopReason: length` 都自动请求 review,无论 response 包含 thinking,text 还是 tool calls.
Controller 提供原 task instruction,最近工具 evidence,未完成 response 或失败 check;Cloud 评估证据,
给出具体下一步及其检查方式,不把未完成 reasoning 或工具输出当作新指令.
强制 review 复用 Cloud session,成功后恢复原 Local conversation;普通 stop,error 和 aborted 不触发 length 恢复.
任何强制 review failure 或缺失有效 `submit_help` 都终止 Local,不自动重试或跳过 review.

Prompt 要求单独调用 check tool.两种 check tools 和 `consult_cloud` 均按 sequential 模式执行;
失败 check 的 review 完成后,同批剩余工具会被 guard 拒绝,由 Local 在下一轮读完反馈再决定操作.
Length review 等待当前 agent loop 结束再以 `steer` 交付,保证 Pi 先检查 compaction,
下一次 Local 请求先读 review.受 context 限制的短 length 等待 native compaction 成功再恢复;
失败时记录 `not_resumed` 并结束,不循环请求 Cloud.
Model 只接收精简 Cloud report 和必要 check output,完整 child trace 留在 event details.
新增轮次共用原 deadline 并计入 usage;普通 Local `medium` 和单次生成上限来自原 model profile.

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

纯文本回复使用 `artifacts: []`,无需发布文件.有候选文件时,`submit_help` 通过内部 MCP publisher 创建独立协作目录,返回
`{status,summary,artifacts,evidence,next_actions,unresolved}`.Controller 收到有效报告后结束 consultation 或 review,
在返回给 Local 的报告上加入 `issue_id` 和 `consultation_id`.
每个 artifact 包含 `{node,path,name,bytes,sha256}`;`path` 是 task node 内真实 absolute path.
Local 通过同一 node 的 task tools 读取或应用文件,无须重新生成内容.名字是受限 ASCII basename,
发布目标由 MCP 分配,Cloud 不能借此选择任意输出路径.

状态为 `proposal_ready`,`needs_evidence`,`blocked`,都表示把控制权交回 Local.
`proposal_ready` 不证明方案正确;缺失 evidence 由 Local 收集,修改与检查也由 Local 执行.
`submit_help` 必须是本轮唯一 tool call,混合 batch 在工具执行前拒绝.发布失败不能成为有效交接;Cloud 可先修正错误再提交.
没有有效报告就停止或 process failure 会关闭 issue;手动咨询可用新 issue 重试,强制 review 则终止 Local.
不通过普通 assistant 文本推断成功,不将 private Verifier 作为求助输入.

## Measurement

记录 issue/consultation IDs,child identity,每次求助关联的 events 和 Local/Cloud usage.
同一 task 的 consultations 共用 child identity;失败后新建 session 使用新 identity.
文件与 session 生命周期分开,artifact 在本次 attempt 内可用;container 清理后只保留 events 中的原始提交及发布记录.
公共预算与解释边界见 [Four Organizations](../../../docs/AGENT-ORGANIZATIONS.md).

当前 policy 为 `review-v7`.Child metadata 使用 `phase: review|consultation`,
`trigger: output_limit|check_failed|on_demand` 和 `review_id`,并保留 issue/consultation IDs.
`agbench.lc.review` started/finished 记录关联 review 生命周期;length 恢复使用同名 custom message,
失败 check 的 tool events 保存检查结果,review ID 和完整 child details.
`run_check` evidence 来自 task MCP command output;`report_check` 标记 `source: local_report`,其真实性仍由 Local 负责.
手动 consultation 与 task tools 可同批按顺序执行,依赖回复的动作留待下一轮决定.旧六字段请求格式不再接受;
不同 policy 的实验应保留各自的 source/image 和 prompt snapshots,不混作同一 policy 的结果.

`review-v7` 在同一 task 内保留 Cloud history,增量传递 evidence,并允许异常 review 与必要 Local compaction 重叠.
Local 可直接结束任务;交付前仍有具体疑问时可按需咨询 Cloud,不设置强制最终 review.私有 Verifier 始终不开放.
