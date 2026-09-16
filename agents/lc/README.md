# Local-Cloud

Local Executor 负责规划,执行,检查和最终交付,可随时向 Cloud Consultant 请求 reasoning assistance.
`review-v7` 在 Local 输出达到单次上限或显式执行检查失败后自动请求 Cloud review.
Cloud 可只读调查并返回建议,诊断或候选代码;Local 评估回复,应用修改并执行检查.文件交付按需使用.
Prompt 鼓励在方案,证据解释或失败原因不确定时优先咨询,也可让 Cloud 分析 Local 提取的信息;常规且依据充分的步骤可独立执行.

## Formal Policy

当前正式 LC 为 `review-v7`,入口保持 `agents/lc/agent.yaml`.不设置最终 review gate.
旧架构和开发配置归档规则见 [Legacy Architectures](../../legacy/README.md).

## Quick Start

从 repository root 构建 image 后执行 smoke attempt:

```bash
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/lc/agent.yaml --timeout 7200 --build
```

先配置 `services/llama-cpp/device.env` 并启动 local service;通过 `.env` 提供 model profile 声明的 cloud credential.

## Contract

`agent.yaml` 是 Runner 入口,父角色引用 `local`,子角色引用 `cloud`.模型,thinking 和 compatibility 来自
[Model Profiles](../../models/README.md).不设 consultation 次数上限或每任务累计 token 阈值;
全部求助共享 attempt deadline,正式 Runner timeout 为 7200 秒.

Local 从第一轮开放七个 task tools,`consult_cloud`,`run_check`,`report_check`,无初始决策 gate.
Cloud 只有 `read/ls/find/grep/submit_help`.两个 check tools 由 LC extension 注册:
`run_check` 经现有 MCP `bash` 执行 task-node command,`report_check` 记录 Local 对检查结果的判断.
`mcp/` 提供七个 task tools 及内部 `publish_help_artifacts`;角色 guard 禁止模型直接调用内部 publisher.
Runner 将 [MCP bundle](mcp/README.md) 只读挂载到 task nodes,文件发布发生在 task container,
并非 Agent container 的 cwd.协作目录与 task workspace 分开,不会自动将候选文件应用到正式输出.
MCP cwd 只决定相对路径解析,不构成额外 filesystem sandbox.

## Implementation

`extension.ts` 加载本目录的 `controller.ts`,`specialist.ts` 和 `prompts/`.
`contract.ts` 定义咨询和检查报告 Schema;`checks.ts:RunCheckParameters/runCheck` 定义并执行 task-node checks.
`artifacts.ts:publishHelpArtifacts` 将候选文件经 MCP 路由到指定 node.
`controller.ts:registerLocalCloud` 管理按需咨询,强制 review 和交接,
`specialist.ts:registerCloudSpecialist` 管理 Cloud 权限及独立 `submit_help`.
共享 [Pi Runtime](../../runtime/pi/README.md) 的 `createPersistentChild` 只提供 process transport.
复制本目录创建 architecture 时,同步修改 YAML id/extension path,MCP image,package names,
MCP Dockerfile COPY/filter paths 和 measurement policy ID,即可独立演进,无需注册共享 policy.

首次咨询或强制 review 才启动 Cloud.手动请求只要求 `question`,可附 `context` 和 `input_refs`.
同一 task 的手动咨询和异常 review 自动复用 Cloud process/context;`follow_up` 可省略,
提供时必须引用当前 issue 和最新 consultation IDs.首次请求附原任务说明,后续请求附新增工具 evidence;
没有新动作也允许澄清.失败 session 会关闭,下一次手动咨询可携带 evidence 新建 session.
Cloud history 使用 Pi 原生 compaction,不同 tasks 不共享 conversation.

所有 Local assistant `stopReason: length` 都触发 review,包括 thinking,text 和 tool-call responses.
Review 在 `turn_end` 异步启动,先保存未完成 response 和新 evidence,与必要的 Pi native compaction 重叠.
完整输出上限在 `agent_end` 排队等待消息;context-clamped length 等待 `session_compact` 成功后排队.
消息的 `message_end` 等待 Cloud 交接,再将实际报告交付 Local,保证下次模型请求在 review 和必要压缩都成功后发生.
Compaction 失败,没有可压缩 history 或被禁用时,context-clamped 恢复按 Pi 原有路径结束,
取消未交付 review 并记录 `not_resumed`;不绕过 native failure 重复恢复.
截断 tool calls 通过公开 `message_end` replacement 移除,使 Pi 退出 tool loop;保留 usage 并单独审计原调用.
普通 error 和 aborted 不触发恢复.原生 compaction 的模型使用仍由 runtime 记录.
`run_check` 收到 MCP `bash` 的 `isError` 时返回 `failed` 并在返回前完成 review;
exit-zero 的语义失败由 Local 显式调用 `report_check(status: failed)` 触发 review.
普通 `bash` exploration error 不自动视作检查失败,transport failure 和 cancellation 也不伪装成已完成的 check.
`passed` 只说明执行没有报告错误;runtime 不保证识别未显式报告的语义失败,检查真实性仍需 evidence 审计.

Local 根据任务要求和实际检查直接交付,不设置强制最终 review 或 Cloud approval gate.
交付前仍有具体疑问时可按需调用 `consult_cloud`.私有 Verifier 始终不开放.

`consult_cloud`,`run_check`,`report_check` 使所在 tool batch 串行执行.失败 check 完成强制 review 后,
guard 拒绝同批剩余工具,由 Local 读完报告再在下一轮选择动作.强制 review 缺失有效交接,
失败或取消时终止 Local,不会绕过 review 继续执行.没有触发条件时仍允许零次 Cloud 调用.
所有新增 Local/Cloud 轮次照常记账,共享原 deadline;普通 Local `medium` 和单次输出上限保持 model profile 设置.

`agbench.lc.review` 记录 started/finished,review ID 和触发原因.Consultation metadata 保留
`phase`,`trigger`,`review_id`,`issue_id`,`consultation_id` 和 `consultation_policy: review-v7`.
Length review 通过同名 custom message 交付,失败 check 通过 tool result 交付;model 读取精简报告,
完整 child details 与检查 evidence 保留在 event details 中.
截断 tool calls 的原文及 content index 记录在 stderr `agbench.lc.truncated_response` 审计事件中,
附原 assistant 的 provider,model,response ID,timestamp 和 usage,不产生第二次 assistant 计费.
原始 `message_update` 保留 streaming 内容,最终 `message_end` 使用移除 calls 后的 content;
审计事件可补回被移除的 calls,Cloud review 仍收到完整原始 content,不伪造 tool execution 或 provider error.
每个 attempt 只保留一个 Cloud session,同时只执行一次 consultation.Local 在咨询期间等待;
已有 background processes 或外部数据仍可能变化,不保证文件 snapshot.结束或取消会清理子进程.
成功 `submit_help` 保留 tool result 并交回控制权.手动咨询没有有效报告或 process failure 时返回错误并关闭 issue,
Local 可携带相关 evidence 创建新 issue;强制 review failure 则终止本次 Local execution.

文件属于本次 attempt,独立于 Cloud session 存活;task container 清理后引用失效.原始提交内容和发布结果保留在 events.
`proposal_ready` 只表示候选方案已经交付,不表示通过任务检查或 Verifier.
协议说明见 [Local Executor And Cloud Consultant](prompts/README.md),真实 Pi 测试见
[LC Integration Tests](../../tests/integration/agents/lc/README.md).

消息长度及文件引用数量不设 Schema 或 runtime 上限.
artifact 数量,文件名长度和内容大小同样仅由 prompts 引导.仍校验结构,node/path boundary,ASCII basename,重复文件名及 byte/hash receipts;实际写入受文件系统和可用资源约束.
