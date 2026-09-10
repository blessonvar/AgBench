# 1f975693-876d-457b-a649-393859e79bf3

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 MP3 提取指定 page numbers.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.
- `environment/assets.json`:固定 MP3 的 SHA256.
- `environment/preflight.py`:运行 ffprobe 和完整 ffmpeg decode,不转写或生成答案.
- `environment/asr/`:固定 CPU ASR CLI,dependency lock,model asset hashes 与公开工具说明.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/1f975693-876d-457b-a649-393859e79bf3/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Offline CPU ASR Revision

`gaia-audio-cpu-asr-r1` 在 decoder-only revision 上提供 `effbench-asr`,由 Agent 通过已有
`bash` 自行调用.所有 architectures 使用相同工具;`/app/TOOLS.md` 公开用法,不包含预转写结果.
固定 `faster-whisper==1.2.1`,`ctranslate2==4.8.2` 和 `small.en` immutable revision,
模型四个 runtime files 在 build 下载并核验 SHA256;运行时 `network: none`,只加载本地模型.
不修改 instruction,输入,GT,原 Verifier 或 MCP tool set.实现与依赖边界见
[`Offline CPU ASR`](environment/asr/README.md).

```bash
docker exec "$EFFBENCH_WORKSPACE_CONTAINER" effbench-asr /app/files/1f975693-876d-457b-a649-393859e79bf3.mp3 --output /app/transcript.json
```

固定 CPU int8,CT2 inference `cpu_threads=2`,`num_workers=1`;这不限制全 process thread 数,
也不等于 Docker quota.模型文件约 464 MiB,完整运行 RAM 以实测为准,不承诺 2 GiB 适用所有输入.
Build 的 `--check` 仅加载模型,不转写任务音频;ASR tool smoke 不等于任务 oracle success.
原 `solution/solve.sh` 保留 hardcoded-answer fixture,用于 `answer_acceptance`,不冒充自动音频求解.
实际录音的独立输入诊断已得到同一页码答案.本轮新 image 三次原 reference→Verifier 均通过,
每轮错误答案反例均被拒绝,当前 revision 为 `ready`,不继承旧 image 的通过次数.

MSI 完整 image build 和三轮 fresh-container 离线转写均已通过.在 validation 的 2 CPU/2 GiB
且无 swap 限制下,每轮 wall time 为 40.84-40.87 s,process peak RSS 为 803.14-803.56 MiB,
未出现 OOM;三轮 transcript hash 一致.这些是该录音的工具实测,不是 task success 或跨硬件保证.
见 [`ASR Validation Evidence`](evidence/asr-validation-20260908/README.md).

## Deployment Regression

2026-09-08 重新构建完整 active Dockerfile,另做一次真实 ASR 和三轮 fresh-container
原 reference→Verifier.三轮 reward 均为 `1`,错误答案 reward 均为 `0`,原 GT/评分不变.
MSI 正式 `:dev` 已切换到验证 image,旧 image 保存在独立 backup tag.
实际 image ID,source hashes,每轮结果及 backup tag 见
[Readiness Evidence](evidence/readiness-20260908/task-result.json).
这是环境与评分链路 readiness,不是 Pi Agent E2E 或自动 input-to-answer reference.

Tests 见 [`ASR Unit Tests`](../../../tests/unit/workloads/gaia_asr/README.md) 和
[`ASR CLI Integration Tests`](../../../tests/integration/workloads/gaia_asr/README.md).

## Historical Decoder-only Revision

`gaia-audio-decoder-r1` 只增加 Debian `ffmpeg=7:5.1.9-0+deb12u1` 提供的 ffmpeg/ffprobe.
不修改录音,题目,GT 或 `network: none`,不配置 ASR/model weights,也不加入 transcript.
Decoder 可用不代表 Agent 能识别录音内容;当前 ASR revision 保留此历史证据.
原 `solution/solve.sh` 和 3 次 oracle pass 只是 hardcoded-answer smoke fixture/evidence.
MSI 完整 active image 与三轮 fresh-container full decode 均已通过:录音为 35.1085 s,
44100 Hz,mono MP3.见 [Decoder Validation Evidence](evidence/validation-20260908/task-result.json).
该历史 revision 未转写或验证真实答案,不构成当前 ASR revision 的 tool validation.

Build 运行固定输入的 probe/full decode,生成 `/opt/effbench/input-check/result.json`,并记录
`dpkg-packages.tsv` 和 `tool-binaries.sha256` 中的实际 package versions/decoder binary hashes.
FFmpeg package version 固定,但 upstream base tag 与其他 OS packages 没有完整 snapshot lock,
因此不宣称整个 image 是 bit-for-bit reproducible.

```bash
docker exec "$EFFBENCH_WORKSPACE_CONTAINER" python3 /opt/effbench/input-check/preflight.py
```

不需要新增 MCP tool,Agent 可以通过已有 `bash` 使用这些 codecs.Host Tests 见
[`GAIA Tests`](../../../tests/integration/workloads/gaia/README.md).
