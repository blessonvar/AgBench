# Local-Cloud

Local Executor 负责规划,执行,检查和最终交付,按需向 Cloud Specialist 请求具体子问题的帮助.
Cloud 使用只读工具调查,通过文件交付候选 patch,script 或诊断;Local 决定如何应用并执行检查.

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

Local 开放七个 task tools 和 `consult_cloud`;Cloud 只有 `read/ls/find/grep/submit_help`.
`mcp/` 提供七个 task tools 及内部 `publish_help_artifacts`;角色 guard 禁止模型直接调用内部 publisher.
Runner 将 [MCP bundle](mcp/README.md) 只读挂载到 task nodes,文件发布发生在 task container,
并非 Agent container 的 cwd.协作目录与 task workspace 分开,不会自动将候选文件应用到正式输出.
MCP cwd 只决定相对路径解析,不构成额外 filesystem sandbox.

## Implementation

`extension.ts` 加载本目录的 `controller.ts`,`specialist.ts` 和 `prompts/`.
`contract.ts` 定义请求,报告与文件引用 Schema;`artifacts.ts` 将候选文件经 MCP 路由到指定 node.
`registerLocalCloud` 管理按需 session 和交接,`registerCloudSpecialist` 管理 Cloud 权限及独立 `submit_help`.
共享 [Pi Runtime](../../runtime/pi/README.md) 的 `createPersistentChild` 只提供 process transport.
复制本目录创建 architecture 时,同步修改 YAML id/extension path,MCP image,package names,
MCP Dockerfile COPY/filter paths 和 measurement policy ID,即可独立演进,无需注册共享 policy.

首次求助才启动 Cloud.同一 issue 的 follow-up 复用 process/context;新 issue 关闭前一个 session 并 fresh start.
每个 attempt 只保留一个 Cloud session,同时只执行一次 consultation.Local 在咨询期间等待;
已有 background processes 或外部数据仍可能变化,不保证文件 snapshot.结束或取消会清理子进程.
成功 `submit_help` 保留 tool result 并交回控制权,没有有效报告的 assistant stop 或 process failure 返回错误并关闭该 issue.
需要重试时将相关 evidence 作为新 issue 提交.

文件属于本次 attempt,独立于 Cloud session 存活;task container 清理后引用失效.原始提交内容和发布结果保留在 events.
`proposal_ready` 只表示候选方案已经交付,不表示通过任务检查或 Verifier.
协议说明见 [Local Executor And Cloud Specialist](prompts/README.md),真实 Pi 测试见
[LC Integration Tests](../../tests/integration/agents/lc/README.md).

消息长度和 evidence/observation/action 数量仅由 prompts 引导,不设 Schema 或 runtime 上限.
artifact 数量,文件名长度和内容大小同样仅由 prompts 引导.仍校验结构,node/path boundary,ASCII basename,重复文件名及 byte/hash receipts;实际写入受文件系统和可用资源约束.
