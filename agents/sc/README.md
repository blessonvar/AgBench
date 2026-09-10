# Single-Cloud

单个 cloud Agent 使用 task tools 完成任务.

## Quick Start

从 repository root 构建 image 后执行 smoke attempt:

```bash
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --timeout 7200 --build
```

含 local 角色时先配置 `services/llama-cpp/device.env` 并启动 local service;
含 cloud 角色时通过 `.env` 提供 profile 声明的 credential.

## Contract

`agent.yaml` 是 Runner 的 public entry point,父角色引用 `cloud`.
`mcp/` 独立定义本 architecture 的 task tools 和可部署 bundle,入口与依赖见 [MCP](mcp/README.md).
Runner 将声明的 MCP bundle 只读挂载到 task nodes,工具在 task environment 内执行.
模型选择,thinking 和 compatibility 来自 [Model Profiles](../../models/README.md).
Runtime 复用 [Pi package](../../runtime/pi/README.md),extension paths 相对 container working directory.
不设每任务累计 token 阈值,Runner deadline 为 7200 秒.
