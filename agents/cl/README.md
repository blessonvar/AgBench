# Cloud-Local

Cloud Planner 通过只读工具了解任务和检查结果,用 `execute_local` 驱动一个持续 Local Executor.
Local 在同一 Pi process/session 内连续完成阶段,直接写入 task artifacts,用 `report_stage` 交还控制权.

## Quick Start

从 repository root 构建 Agent/MCP images,配置 local service 和 cloud credential 后执行:

```bash
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/cl/agent.yaml --timeout 7200 --build
```

含 local 角色时先配置 `services/llama-cpp/device.env` 并启动 local service.
模型和 thinking 来自 [Model Profiles](../../models/README.md),YAML 只引用 `cloud` 和 `local`.

## Public Entry Points

- `agent.yaml`:Runner 的 architecture declaration,指定 CL MCP image 和 Cloud extension.
- `extension.ts`:创建按 attempt 独占的持续 Executor,注册 Cloud controller.
- `controller.ts:registerCloudLocal`:实施 Cloud 工具权限,单阶段 admission,usage/deadline 和最终 cleanup.
- `executor.ts`:Local 角色 extension,开放七个环境工具和 `report_stage`,禁止递归委派.
- `contract.ts`:阶段参数,报告,文件引用和 transport marker 的 Schema 与 validators.
- [MCP](mcp/README.md):独立的环境工具 server/bundle,由 Runner 只读挂载到 task nodes.

## Contract

Cloud 工具为 `read/ls/find/grep/execute_local`;Local 工具为 `read/bash/edit/write/ls/find/grep/report_stage`.
环境工具在 task containers 中执行;`execute_local` 和 `report_stage` 属于本 architecture 的协作协议.
Cloud 一次下发完整阶段,不逐条调度 shell commands.详细产物和 evidence 直接保存在 task filesystem,
报告只返回简短摘要及 `{node,path}` 引用.Cloud 按需检查原文件,不能仅凭 completed 宣称 task 正确.
字符串长度上限由 runtime validators 强制执行,在 tool description 中提示;不把这些上限展开为
模型的 JSON Schema `maxLength`,避免 llama.cpp 的 grammar complexity limit 拒绝整个请求.

每个 attempt 最多一个 Local process,阶段之间保留对话并启用 Pi auto-compaction;
这不保证 inference service 保留 KV cache.任何时刻只运行一个 Local stage,不复用其他 attempt 的 session.
删除旧 `subagent` 批量接口,8-child limit 和单次 repair 限制;阶段总数由共同 7200 秒 deadline 约束,
不设每任务累计 token 阈值.外部取消或 process/protocol failure 后不隐式创建替代 Executor.

`report_stage` 必须独占 tool batch,通过 pinned Pi 原生 `terminate:true` 结束本轮执行.
混合 report batch 在产生环境副作用前整体拒绝.Local 的普通 assistant stop 不构成成功交接.
Cloud 最终结束或 session shutdown 时关闭 Local;usage 和阶段关联写入原始 child events.

详细角色说明与协议示例见 [Stage Policy](prompts/README.md).
共享 [Pi Runtime](../../runtime/pi/README.md) 仅提供 process transport,不导入 CL 策略.
复制架构时修改 YAML,package/image names 和 MCP Dockerfile 路径,并在本目录独立维护 controller,
executor,prompts 和 Schema.无需注册共享 policy.
