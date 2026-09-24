# Verifier Integration Tests

`test_shared_verifier.py` checks the real Docker/Harbor boundary: late private-test injection,
default-user execution, final-response transfer, reward retrieval, and bounded tar artifact export.
No provider or Pi is used. The test skips without `AGBENCH_TEST_VERIFIER_IMAGE`.

## Commands

```bash
AGBENCH_TEST_VERIFIER_IMAGE=agbench/read-hello:dev \
uv run --project runner pytest \
  tests/integration/runner/verifier/test_shared_verifier.py
```
