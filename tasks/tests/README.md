# Development Tasks

这里保存可由 Runner 执行的开发任务,不属于正式 60-task suite:

| Task ID | Purpose |
| --- | --- |
| read-hello | 单节点 MCP 和 Verifier smoke |
| read-hello-two-node | 多节点工具路由 smoke |
| read-hello-two-node-subagents | 强制 exactly-two children 的 mechanism fixture,不作为四种架构共同评测任务 |
| tb2-fix-git | 保留的 Terminal-Bench 2 开发任务,来源记录随 task 保存 |

## Quick Start

```bash
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
```

根目录 `tests/` 保存项目软件 Tests;本目录各 task 下的 `tests/` 是私有 Harbor Verifier.
Task public boundary 见 [Tasks](../README.md).


## Architecture Tools

开发任务只提供数据,environment 和 Verifier,MCP 实现位于 `agents/<architecture>/mcp/`.
原 two-node Python `read` fixture 已迁移到 architecture 提供的 Pi 工具,不再自带仅允许 `read`
的 inventory 或额外 workspace path confinement.相对路径以 node 的 `workspace` 为 cwd,
文件权限由 task container 隔离.两节点输入,题面和评分保持不变.
MCP 行为验证集中在 `tests/unit/agbench/agents/mcp/`,真实跨 container 路由见 Runner Integration Tests.
