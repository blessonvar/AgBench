# Resource Collector Integration Tests

`test_startup_discovery.py` starts 1 or 8 real containers between enumeration and subscription to
verify event replay recovers all scopes, produces cgroup samples, and avoids duplicate registration.
It calls no LLM and removes only its own containers. It skips without an explicit image.

## Commands

```bash
AGBENCH_TEST_RESOURCE_IMAGE=agbench/read-hello:dev \
uv run --project runner pytest tests/integration/runner/resources -q
```
