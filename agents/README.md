# Agent Architectures

每个目录是独立被测 architecture.YAML 指定 Pi extension 和 MCP image,协作逻辑,prompts 与
`mcp/` server 由该目录拥有.四份 MCP package 独立注册工具,不互相导入实现.

| Directory | Architecture | Entry point |
| --- | --- | --- |
| sl | Single-Local | [agent.yaml](sl/agent.yaml),原生 Pi |
| sc | Single-Cloud | [agent.yaml](sc/agent.yaml),原生 Pi |
| cl | Cloud-Local | [agent.yaml](cl/agent.yaml),[extension.ts](cl/extension.ts) |
| lc | Local-Cloud | [agent.yaml](lc/agent.yaml),[extension.ts](lc/extension.ts) |

SL/SC 不需要空 architecture extension.CL/LC 各自持有 controller,prompts 和通信 Schema,
不使用 `PI_SUBAGENT_POLICY` 选择实现.模型角色由项目 model profile 解析.

## Quick Start

从 repository root 构建 Agent 与 architecture MCP images,配置 cloud credential 后执行 smoke:

```bash
pnpm install --frozen-lockfile
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
```

含 local 角色的架构需先准备 device.env,模型和 local service.
四种架构共用 `agbench/pi:dev`,每次只加载 YAML 声明的 architecture extension;
Runner 注入 MCP adapter,model profile 注入需要的 local provider.同一构建命令还按各 architecture
的 `mcp/Dockerfile` 构建独立 MCP images;`pnpm --dir runtime/pi image:build --dry-run` 可查看构建计划.

## Boundaries

[Shared Pi Runtime](../runtime/pi/README.md) 只提供依赖,provider,child process transport,
usage/deadline 和通用 tool guard,不导入任何 architecture controller 或 role prompt.
Runner 管理 attempt 和资源测量,不判断 architecture 类型.它按 immutable image ID 提取 MCP
bundle,只读挂载到 task container 的 `/opt/agbench/mcp`,在 task 声明的 workspace 内启动 server.
Agent container 不直接访问 task filesystem,也不获得 Docker authority.

MCP inventory 由 architecture 的 `agent.yaml:mcp.tools` 声明,角色权限由其 controller 实施.
四个 MCP 均提供七个 Pi task tools,LC 另有仅供内部调用的 artifact publisher.
CL 使用 Cloud 只读规划与单个持续 Local Executor.LC 的 `review-v7` 从首轮允许 Local 执行和按需咨询,
在 Local output length 或显式检查失败后自动请求只读 Cloud review,返回推理建议或 task-node 候选文件.
LC extension 的 `run_check` 经现有 MCP `bash` 执行检查,`report_check` 记录 exit-zero 等语义结果;
未显式报告的语义失败不保证被识别.检查与 review 都保留原 deadline 和 model thinking 设置.
工具 cwd 不构成额外路径 sandbox;文件可见性由 task container 边界决定.模型和 API credentials 不进入 MCP bundle.
相对 extension paths 以 container `runtime.working_directory` 为基准,当前为 `/opt/agbench`.
公开 YAML contract 见 [Configuration](../docs/CONFIGURATION.md),角色限制见 [Organizations](../docs/AGENT-ORGANIZATIONS.md).

## Add An Architecture

```bash
cp -r agents/cl agents/my-architecture
```

修改新目录 `agent.yaml` 的唯一 `id` 和 extension path 为 `agents/my-architecture/extension.ts`,
并修改 `package.json` 与 `mcp/package.json` 的 package name,MCP server identity,`mcp.image`
和 `mcp/Dockerfile` 中本目录的 COPY/filter.工具定义在 `mcp/server.mjs`,无需修改 task.
在本目录修改 `controller.ts`,`contract.ts`,`executor.ts` 和 `prompts/`,
`extension.ts` 使用相对 import 和 `import.meta.url` 加载自己的文件,无需在共享 runtime 注册新 policy.
Extension 中 measurement policy ID 也应改为自己的名称.
独立短调用可通过 `createChildRunner` 传入 role-to-prompt mapping;持续角色可使用
`createPersistentChild` 传入 role,prompt 和角色 extension.自定义通信可实现对应的 transport 接口.

```bash
pnpm install --no-frozen-lockfile
pnpm --dir runtime/pi image:build
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/my-architecture/agent.yaml --build
```

修改实现或 prompts 后重建 image;有独立依赖环境时也可在 YAML 指定自定义 image.
Tests 集中于 `tests/`,应覆盖真实 extension 加载,角色权限和通信行为.

LC 同一 task 自动复用 Cloud history;输出 length review 与必要 Local compaction 可重叠,恢复等待两者完成.
Local 可直接结束任务;交付前仍有具体疑问时可按需咨询 Cloud,不设置强制最终 review.私有 Verifier 始终不开放.
