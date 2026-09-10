# TUA079 Audio Preflight Integration Tests

`test_preflight.py` 使用真实 FFmpeg/ffprobe 检查 MP3 full decode 和初始 title/artist,验证 HTML
及已填写 metadata 被拒绝.短合成音频只属于 Tests,不会替换正式 workload 输入.依赖缺失时明确 skip.
正式五首原音频的 MSI preflight evidence 另见 workload README.

```bash
UV_CACHE_DIR=/tmp/agbench-uv-cache uv run --project runner pytest tests/integration/tasks/tua079_audio
```
