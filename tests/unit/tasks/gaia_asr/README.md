# GAIA ASR Unit Tests

`test_asr.py` checks fixed CPU/offline/environment settings, missing weights/version/backend failures,
consumption of lazy segments, CLI JSON/errors, streamed checksum downloads, preservation on failure,
and unchanged instructions/ground truth/tools. Fake Whisper/download responses are not ASR quality
evidence. Real image smoke is under `tests/integration/tasks/gaia_asr/` and requires an explicit image.
Stable IDs and source manifests preserve provenance. Schema 2 workspace/MCP migration does
not change ASR image or private input/verifier boundaries.

## Commands

```bash
UV_CACHE_DIR=/tmp/effbench-asr-tests uv run --no-sync --project runner pytest tests/unit/tasks/gaia_asr
```
