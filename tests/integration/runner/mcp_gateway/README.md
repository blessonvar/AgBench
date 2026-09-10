# MCP Gateway Integration Tests

通过真实 Unix socket,Node bridge,Docker containers 和 architecture MCP bundle 验证执行边界.

- `test_mcp_gateway.py`:四种 architecture 各自的七工具 inventory,非 root task user,双 node
  workspace 路由,读写编辑与搜索,只读 bundle mount,capability 拒绝,长 bash cancellation 和后续连接复用.
- `fixture/Dockerfile`:不含 Node/Pi/MCP 的离线 Debian task image,用于证明 architecture bundle 自包含.

不调用模型.先构建 architecture images 与 fixture,未设置 image 时跳过:

```bash
pnpm --dir runtime/pi image:build
docker build -t agbench/mcp-test-task:dev tests/integration/runner/mcp_gateway/fixture
AGBENCH_TEST_MCP_GATEWAY_IMAGE=agbench/mcp-test-task:dev \
uv run --project runner pytest tests/integration/runner/mcp_gateway
```
