# Workload MCP Integration Tests

Historical task-owned MCP tests remain here. `test_stdio.py` targets the former two-node Python
read server; `test_docker_stdio.py` probes a running task container and skips without
`AGBENCH_TEST_WORKLOAD_CONTAINER`. Task-owned MCP source was removed during architecture migration,
so the old Host invocation is not a current setup path. Use `tests/integration/runner/mcp_gateway/`
and `tests/integration/agents/mcp/` for the supported deployment boundary.
