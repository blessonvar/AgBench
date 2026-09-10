# Pi MCP Adapter Tests

该目录验证 runtime configuration,workload exact tool contract,cross-node compatibility 和
required `node` routing boundary.这些 Tests 不连接 Docker 或真实 MCP server.

## Test Files

- `node-config.test.ts`:验证schema v2,Unix gateway capability,exact tools和public node constraints.
- `tool-contract.test.ts`:验证 uniform inventories,schema compatibility,reserved `node`,schema injection 和 argument routing.
- Startup deadline tests位于[`tests/unit/agbench/mcp/`](../../../../tests/unit/agbench/mcp/),
  同一test command一并运行.

## Run

```bash
pnpm --filter @agbench/pi-mcp-adapter test
```
