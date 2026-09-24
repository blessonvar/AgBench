# MCP Gateway Integration Tests

Real Unix sockets, Node bridge, Docker task containers, and MCP bundles verify execution boundaries.

- `test_mcp_gateway.py`: all four inventories, non-root users, two-node routing, read/write/edit/search,
  read-only mounts, capability rejection, long-command cancellation, and connection reuse.
- `fixture/Dockerfile`: offline Debian without Node/Pi/MCP, proving bundle self-containment.

No models are called. Build images/fixture first; tests skip without the explicit task-image setting.

## Commands

```bash
pnpm --dir runtime/pi image:build
docker build -t agbench/mcp-test-task:dev tests/integration/runner/mcp_gateway/fixture
AGBENCH_TEST_MCP_GATEWAY_IMAGE=agbench/mcp-test-task:dev \
uv run --project runner pytest tests/integration/runner/mcp_gateway
```
