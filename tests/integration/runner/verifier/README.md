# Verifier Integration Tests

该目录通过真实 Docker container 验证 AgBench Runner 和 Harbor-compatible shared Verifier boundary.

## Test Files

- `test_shared_verifier.py`:验证 private tests late injection,container execution,final response handoff,reward download 和真实 Docker tar artifact export.

Test 不调用 model provider 或 Pi.未设置 `AGBENCH_TEST_VERIFIER_IMAGE` 时跳过,避免普通 Test run 强制依赖 Docker daemon.

## Run

从 repository root 执行:

```bash
AGBENCH_TEST_VERIFIER_IMAGE=agbench/read-hello:dev \
uv run --project runner pytest \
  tests/integration/runner/verifier/test_shared_verifier.py
```
