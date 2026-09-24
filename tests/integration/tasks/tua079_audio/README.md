# TUA079 Audio Preflight Integration Tests

`test_preflight.py` uses real ffmpeg/ffprobe to verify full MP3 decode and initial title/artist fields,
reject HTML and prefilled metadata. Short synthetic audio is test-only and never replaces formal
inputs. Missing dependencies cause explicit skips. Formal input sources and hashes remain in the task asset manifest.

## Commands

```bash
UV_CACHE_DIR=/tmp/agbench-uv-cache uv run --project runner pytest tests/integration/tasks/tua079_audio
```
