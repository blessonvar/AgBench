# GAIA ASR CLI Integration Tests

`test_cli.py` runs only with an explicit image. It resolves immutable identity and starts three fresh
offline containers limited to 2 CPUs and 2 GiB, invokes real `effbench-asr`, and records logs, wall time,
RSS, cgroup events, settings, and cleanup. It verifies UUID names/labels before removing only its own
containers and retains partial timeout logs. The first round also captures weight hashes, dependency
versions, and model-load checks without another transcription.

No builds, LLM calls, ground-truth reads, task verification, or answer-correctness claims occur.
Evidence directories must be new. A skip or transcription smoke is not oracle success. Validation
quotas do not change formal Runner quotas. Historical API/environment names belong to imported fixtures.

## Commands

```bash
EFFBENCH_TEST_GAIA_ASR_IMAGE=effbench-validation/gaia-cpu-asr:YOUR_UNIQUE_TAG \
EFFBENCH_TEST_GAIA_ASR_EVIDENCE_DIR=/tmp/gaia-asr-YOUR_UNIQUE_RUN \
uv run --no-sync --project runner pytest tests/integration/tasks/gaia_asr -q
```
