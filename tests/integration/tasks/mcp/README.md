# Workload MCP Integration Tests

- `test_stdio.py`:通过真实 MCP stdio subprocess 验证 `read-hello-two-node` Python server
  的 exact `read` inventory 和 execution.
- `test_docker_stdio.py`:通过 `docker exec` 验证已启动 `read-hello` container 中的 Pi
  default coding tool inventory 和 `read` execution;未设置
  `AGBENCH_TEST_WORKLOAD_CONTAINER` 时跳过.

从 repository root 运行 host stdio Tests:

```bash
uv run --project tasks/tests/read-hello-two-node/mcp pytest \
  tests/integration/tasks/mcp/test_stdio.py
```
