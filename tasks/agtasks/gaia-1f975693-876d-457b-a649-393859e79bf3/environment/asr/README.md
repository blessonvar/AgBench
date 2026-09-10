# Offline CPU ASR

此目录为当前 workload 提供 English ASR.所有 Agent architectures 使用相同 image 和已有
`bash` tool,不新增 MCP tool 或长期 ASR service,不包含任务答案或预先生成的 transcript.

## Quick Start

完成 workload image build 后:

```bash
effbench-asr --check
effbench-asr /app/files/1f975693-876d-457b-a649-393859e79bf3.mp3 --output /app/transcript.json
```

`/app/TOOLS.md` 提供 Agent 可发现的用法.`cli.py:transcribe(path)` 返回 JSON-compatible
segments/text,实际 wall time 和 Linux process peak RSS;`main(argv)` 是 CLI entrypoint.
`--check` 仅检查依赖并加载本地模型,不读取任务录音或转写.

## Fixed Boundary

- `requirements.lock` 固定完整 Python dependency closure 和 wheel hashes,使用 Python 3.11
  Linux x86_64 binary wheels 解算;build 使用 `pip --require-hashes --only-binary=:all:`.
- `download_model.py:download_model(manifest_path, output)` 仅在 build 下载 `model.json` 中的
  四个 runtime files,流式验证 size/SHA256 后才替换目标,不会把大权重加入 Git.
- 模型使用 immutable Hub revision,运行时必须从 `/opt/effbench/asr/model` 加载;
  `local_files_only=True` 和 `HF_HUB_OFFLINE=1` 禁止网络 fallback.缺文件直接失败.
- CPU int8,CT2 `cpu_threads=2`,`num_workers=1`,English,beam size 5,temperature 0,VAD off.
  同时固定 OMP/MKL/OpenBLAS/NumExpr 设置并关闭 tokenizer parallelism.CT2 的两线程是
  inference 配置,不是全 process thread 数或 Docker CPU quota;Agent 多次并行调用仍会叠加资源.
- 不承诺不同 CPU/backend 的 bitwise transcript 相同,也不承诺 2 GiB memory 足够.
  原 OS/base tag 尚未完整 snapshot-lock;保存实际 image ID/package evidence,不宣称 bit-for-bit image.
- 工具不会读 private GT,不会写答案文件.真实转写 smoke 只能证明工具可用,不能替代 oracle validation.

## Sources

- [faster-whisper v1.2.1](https://github.com/SYSTRAN/faster-whisper/tree/v1.2.1)
- [CTranslate2 installation](https://opennmt.net/CTranslate2/installation.html)
- [Pinned model](https://huggingface.co/Systran/faster-whisper-small.en/tree/d1d751a5f8271d482d14ca55d9e2deeebbae577f)

Model license 为 MIT.模型约 464 MiB;运行 RAM 和 latency 以独立 MSI validation evidence 为准.
依赖更新必须重新解算 lock,验证 hashes,重跑 ASR tool Tests,并创建新 workload revision.
