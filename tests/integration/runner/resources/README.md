# Resource Collector Integration Tests

`test_startup_discovery.py` 在initial enumeration之后,subscription之前启动1或8个真实Docker
containers,验证历史start events能补回所有scopes,产生cgroup samples且不重复注册.
不调用LLM,只删除本次Test创建的containers.未指定image时跳过.

```bash
AGBENCH_TEST_RESOURCE_IMAGE=agbench/read-hello:dev \
uv run --project runner pytest tests/integration/runner/resources -q
```
