# Pi MCP Adapter

A generic adapter between Pi tools and task-node MCP servers. It loads Runner configuration, discovers
each node's tools, validates the architecture's exact inventory and compatible cross-node schemas,
and registers each tool with a required `node` routing argument.

## Responsibility Boundary

The adapter validates `AGBENCH_MCP_NODES_FILE`, connects through the per-attempt Unix socket capability,
checks identical tool names/descriptions/input and optional output schemas across nodes, rejects
preexisting reserved `node` parameters, routes calls after removing `node`, and closes connections
at session shutdown. It does not implement task tools, start containers, choose models, write benchmark
events, or execute verifiers. Tool implementations belong to `agents/<architecture>/mcp/`.

## Key Invariants

Root discovery consumes `AGBENCH_PI_STARTUP_DEADLINE_NS` and shares the Runner's 120-second readiness
budget across initialization and all `listTools` pages. The variable is removed before children can
inherit it. Standalone probes get their own 120-second budget. Execution connections do not reuse the
startup deadline. `callTool` uses explicit bash timeout plus 5 seconds, or a default 2 hours; the Runner
attempt deadline still takes precedence. Pi cancellation propagates to MCP.

Typed images are passed only to models declaring image input. Text-only models receive a clear
undelivered-content notice. Binary image/audio content is not serialized as text, and no OCR/ASR
capability is implicitly added. `tools` is the exact ordered declaration inventory. Every call,
including single-node calls, requires `node`. Container names and commands remain Host-only routes;
Agent configuration exposes neither Docker authority nor Docker socket access. Launch Pi with
`--no-builtin-tools` to use only explicit adapter tools.

## Configuration, Probe, And Launch Examples

```text
AGBENCH_MCP_NODES_FILE=/absolute/path/to/mcp-nodes.json
```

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

```text
read(node,path,offset,limit)
```

```json
{
  "node": "node_1",
  "path": "hello-1.md"
}
```

```json
{
  "path": "hello-1.md"
}
```

```bash
AGBENCH_MCP_NODES_FILE=/absolute/path/to/mcp-nodes.json \
pnpm --filter @agbench/pi-mcp-adapter probe
```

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

```bash
pnpm --filter @agbench/pi-mcp-adapter check
pnpm --filter @agbench/pi-mcp-adapter test
```

## Public Entry Points

- `src/node-config.ts`: `loadMcpRuntimeConfig()` and `loadMcpRuntimeConfigFromEnvironment()`.
- `src/mcp-client.ts`: `connectMcpNode()` and `discoverMcpNodeTools()`.
- `src/tool-contract.ts`: `createRoutedToolInventory()` and `routeToolArguments()`.
- `src/extension.ts`: discover, validate, register, and forward Pi tools.
- `src/probe.ts`: print the routed inventory after containers/configuration are ready.
- `src/startup-deadline.ts`: consume the root deadline and compute remaining startup time.
- `src/tool-execution.ts`: request budgets, cancellation, and typed content mapping.
- `gateway-stdio.mjs`: bridge Agent stdio to the Host Unix socket.

The Runner packages the extension and bridge in the Agent image. The Host gateway validates capability
and node before invoking `docker exec --interactive`. Examples are in `tasks/tests/read-hello/` and
`tasks/tests/read-hello-two-node/`. Tests exercise the adapter without granting Agent Docker access.
