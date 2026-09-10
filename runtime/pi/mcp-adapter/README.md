# Pi MCP Adapter

在 Pi tool boundary 和 workload environment MCP nodes 之间提供通用 adapter.

Adapter 读取 Runner 生成的 runtime configuration,动态发现每个 node 的 tools,验证 architecture
exact tool contract 和 cross-node schema compatibility,再将每个 MCP tool 注册为一个带 required
`node` argument 的 Pi tool.

## Responsibility Boundary

本 module 负责:

- 读取和验证 `AGBENCH_MCP_NODES_FILE`.
- 通过Runner颁发的per-attempt Unix socket capability连接Host MCP gateway.
- 验证每个 node 的 tool names 与 architecture exact contract 一致.
- 验证所有 nodes 的同名 tool definitions 一致.
- 拒绝原始 MCP tool 使用 reserved `node` argument.
- 注入 required `node` routing argument.
- 将 execution 转发到选定 node.
- 在 Pi session shutdown 时关闭 MCP connections.

本 module 不实现 task tools,不启动 containers,不选择 model,不保存 benchmark events,也不执行
Verifier.MCP server/tool implementation 属于 `agents/<architecture>/mcp/`,由 Runner 部署到 task node.

## Key Invariants

Root discovery消费Runner提供的`AGBENCH_PI_STARTUP_DEADLINE_NS`,与Pi readiness共享120s
startup预算.初始化和各node的每页`listTools`均使用相同monotonic截止点的剩余时间.
该变量消费后删除,不传给subagent;standalone extension/probe使用独立120s预算.
仅startup discovery使用该deadline,后续execution connection不复用startup预算.
`callTool`显式使用bash的`timeout`秒数加5s传输预算;未指定时默认2h,不再使用SDK默认60s.
Pi cancellation转发到MCP request,Runner attempt hard deadline仍优先,不是新增2h保证执行时间.
image只向声明支持image input的model传递typed block;text-only模型收到明确未交付提示.
不把image/audio或其他binary payload序列化成文字,也不隐式增加OCR/ASR能力.

Runtime configuration 通过 absolute path 传入:

```text
AGBENCH_MCP_NODES_FILE=/absolute/path/to/mcp-nodes.json
```

Document format:

```json
{
  "schema_version": 2,
  "tools": ["read"],
  "gateway": {
    "transport": "unix",
    "socket": "/run/agbench/runtime/mcp-gateway.sock",
    "token": "<per-attempt-capability>"
  },
  "nodes": [
    {
      "id": "node_1",
      "description": "Contains hello-1.md."
    },
    {
      "id": "node_2",
      "description": "Contains hello-2.md."
    }
  ]
}
```

`tools` 是 Agent declaration 中 `mcp.tools` 声明的 exact ordered tool set.每个 node 必须暴露相同 names,description,
`inputSchema` 和 optional `outputSchema`.

Agent-visible tool name 等于 MCP tool name:

```text
read(node,path,offset,limit)
```

`node` 始终 required,Single-node 也不提供 implicit default:

```json
{
  "node": "node_1",
  "path": "hello-1.md"
}
```

Adapter 删除 `node` 后向选定 MCP server 发送:

```json
{
  "path": "hello-1.md"
}
```

Container和MCP command只保存在Host gateway routes中,不得进入Agent config或model tool
arguments.Agent container不具有Docker socket或Docker CLI.

Runner 必须使用 Pi `--no-builtin-tools`,从而禁用 built-in tools 并保留 explicit adapter tools.

## Probe

先启动 workload containers 并生成 runtime configuration,然后运行:

```bash
AGBENCH_MCP_NODES_FILE=/absolute/path/to/mcp-nodes.json \
pnpm --filter @agbench/pi-mcp-adapter probe
```

Two-node `read` inventory 的关键输出:

```json
{
  "nodeCount": 2,
  "toolCount": 1,
  "tools": [
    {
      "name": "read",
      "nodes": [
        {"id": "node_1", "description": "Contains hello-1.md."},
        {"id": "node_2", "description": "Contains hello-2.md."}
      ]
    }
  ]
}
```

## Pi RPC Launch

正式attempt由Runner把本extension和`gateway-stdio.mjs`构建进Agent image.Bridge透明转发MCP
stdio bytes,Host gateway验证capability和node后执行`docker exec --interactive`.

```bash
AGBENCH_MCP_NODES_FILE=/run/agbench/runtime/mcp-nodes.json \
node_modules/.bin/pi \
  --mode rpc \
  --no-session \
  --no-extensions \
  --no-skills \
  --no-prompt-templates \
  --no-builtin-tools \
  --extension /opt/agbench/runtime/pi/mcp-adapter/src/extension.ts
```

## Public Entry Points

- `src/node-config.ts`
  - `loadMcpRuntimeConfig()`:读取 exact tools 和 runtime nodes.
  - `loadMcpRuntimeConfigFromEnvironment()`:从 environment 加载 configuration.
- `src/mcp-client.ts`
  - `connectMcpNode()`:通过per-attempt gateway连接node MCP stdio server.
  - `discoverMcpNodeTools()`:发现一个 node 的 tools.
- `src/tool-contract.ts`
  - `createRoutedToolInventory()`:验证并生成 Agent-visible routed tools.
  - `routeToolArguments()`:解析 target node 并删除 reserved argument.
- `src/extension.ts`:发现,验证,注册和转发 Pi tools.
- `src/probe.ts`:输出 Agent-visible routed inventory.
- `src/startup-deadline.ts`:消费root deadline并计算MCP startup request的剩余预算.
- `src/tool-execution.ts`:execution request budget,cancellation和typed tool content映射.
- `gateway-stdio.mjs`:在Agent内桥接MCP stdio和Host Unix socket.

## Tests

```bash
pnpm --filter @agbench/pi-mcp-adapter check
pnpm --filter @agbench/pi-mcp-adapter test
```

相关 workload examples:

- `tasks/tests/read-hello/`
- `tasks/tests/read-hello-two-node/`
