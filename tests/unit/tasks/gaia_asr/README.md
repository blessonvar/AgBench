# GAIA ASR Unit Tests

`test_asr.py` 验证固定 CPU/offline/environment 配置,缺权重/版本或 backend 不符时 fail closed,
lazy segments 的真实消费,CLI JSON/错误输出,流式 hash 下载与失败时保留原文件,以及题面/GT/tool set
不变.使用假的 WhisperModel 和下载 response,不执行模型,不把 mocked text 当作识别能力 evidence.

```bash
UV_CACHE_DIR=/tmp/effbench-asr-tests uv run --no-sync --project runner pytest tests/unit/tasks/gaia_asr
```

真实 image CLI 的三轮离线 smoke 位于 `tests/integration/workloads/gaia_asr/`,需要显式指定 image.

Task fixtures 使用 `tasks/agtasks/` 的稳定 ID.原声明/Dockerfile 的 evidence 通过导入记录中的原文校验,适配后的打包文件另有严格差异检查.

Schema 2 通过显式 workspace 绑定 Agent MCP,ASR 镜像与 private input/Verifier 的边界断言保留.
