# Pi Runtime

提供四种 architecture 共用的 Pi execution infrastructure,不定义调度策略或角色 prompts.

## Quick Start

Host 需已安装 pnpm,安装方式见项目 README.从 repository root 执行:

```bash
pnpm install --frozen-lockfile
pnpm --dir runtime/pi check
pnpm --dir runtime/pi image:build
pnpm --dir runtime/pi image:build --dry-run
```

`image:build` 自动读取 `agents/*/agent.yaml`,构建声明的 Agent image 和每个 architecture 独立的 MCP bundle image.
新增 architecture 使用自己的 `mcp/Dockerfile`,build context 为项目根目录;无需修改架构 registry.
`--dry-run` 显示实际 Docker commands.同一 image 声明不同 Dockerfile 时拒绝构建.

`Dockerfile` 通过 npm 安装项目 `packageManager` 声明的 pnpm 版本,然后构建 `agbench/pi:dev`,在 `/opt/agbench` 保留 `agents/` 和 `runtime/` 布局.
Pi executable 为 `runtime/pi/node_modules/.bin/pi`.Architecture YAML 的相对 extension path
从 `/opt/agbench` 解析.新 architecture 的 workspace dependencies 需更新 lockfile 并重建 image.

## Public Entry Points

- [mcp-adapter/](mcp-adapter/README.md):共享 Pi MCP tool 注册,node 路由和 Host gateway 连接.

- `build-images.mjs:imageBuildCommands`:从 project root 发现 architecture declarations 并生成去重的 Docker build commands.

- `launcher.ts:createChildRunner`:接收 architecture 提供的 policy identity,role prompts 和 child prompt,
  返回隔离 child launcher;identity 只写入 measurement,不用于调度分支.
- `persistent-child.ts:createPersistentChild`:接收固定 role,prompt 和显式 executor extensions,
  返回 `run(request,ctx)` 与 `close()`.多个阶段顺序复用一个 Pi RPC 内存 session,由 request signal 继承总 deadline.
- `child-contract.ts`:controller 到 launcher 的请求,usage callback 和 outcome TypeScript contract.
- `read-only.ts`:按 `toolAccess` 对 child 应用只读或无工具限制.
- `extensions/local.ts`:根据 model profile 注入的信息注册 local provider.
- `extensions/organization-budget.ts`:parent/child usage accounting,deadline 和显式 opt-in token limits.
- [container/](container/README.md):Pi RPC wrapper 和常驻 Agent service transport.

## Invariants

Runtime 不导入 `agents/` 中的实现.角色名由调用者声明,未知角色在 spawn 前拒绝.
隔离 launcher 不加载 architecture extension.持续 launcher 只加载调用者显式传入的 executor extensions,
不自动加载 parent coordinator;model 和 thinking 使用既有 `PI_SUBAGENT_MODEL` 与 `PI_SUBAGENT_THINKING`.
Tool-free child 不加载 MCP,不继承 `AGBENCH_*` workload environment.
Parent 独占 measurement FD,child events 保留独立 identity,usage 实时转发,取消等待 process 退出.
持续 child 的 identity 和 event sequence 跨阶段保持连续,parent tool call 随阶段更新;每个 `message_end`
只计账一次,`compaction_end` 的额外 usage 独立计账.阶段结束等待 `agent_settled`,涵盖 auto-compaction 和 retry.
持续 child 默认启用 Pi auto-compaction;`--no-session` 仅关闭磁盘 session 持久化,保留 process 内 context.
外部取消或 `close()` 先发送 RPC abort,等待 MCP cancellation 后关闭 process;无响应时升级 SIGTERM/SIGKILL.
每个 child 使用独立 MCP startup deadline,不继承 parent 已消耗的时限.
启动或协议错误不会隐式替换 session.默认 RPC response deadline 为 120 秒,每步 shutdown deadline 为 5 秒.
正式架构不设置累计 token 阈值;budget helper 的显式 limits 在 response 结束时计账,不提供严格 reservation.
Credentials 仅由 Runner 按 profile allowlist 注入,不进入 task container.

配置语义见 [Configuration](../../docs/CONFIGURATION.md),artifact boundary 见 [Artifacts](../../docs/ARTIFACTS.md).
