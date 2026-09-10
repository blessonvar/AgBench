# 079-fix-mp3-metadata

本 workload 从 pinned TUA-Bench package 导入.任务摘要:按 filenames 修复 MP3 metadata.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.
- `environment/audio-inputs.json`:五首原音频的固定来源,size,SHA256 和恢复 provenance.
- `environment/audio_inputs.py`:Build-only preflight,不参与 Agent execution 或 Verifier.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/079-fix-mp3-metadata/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Input Revision

`mp3-inputs-v1-20260908` 修复 Huang An 输入实际为 Google Drive warning HTML 的问题.恢复使用
原 HTML 和历史成功 attempt 引用的同一 Drive file id,冻结未写标签的原始 bytes 为
`environment/input/original-huang-an.mp3`.其他四首从固定 Hugging Face commit 下载.

Build 通过 `build_setup.py` 调用 `audio_inputs.prepare_audio_inputs(manifest_path,output_dir,cache_dir)`,
逐一检查 size,SHA256,MP3 audio,positive duration,空 title/artist 和 FFmpeg 完整 decode.
已有 cache/target 也必须验证;坏文件直接报错,不会静默覆盖.下载通过临时文件验证后安装.
该输入修订不新增评分判据,当时的 instruction,reference 和 Verifier 保持不变,包括
missing-input download 行为.其他无关 build downloads 仍未冻结,不能宣称整个 image 完全离线可复现.

单独检查输入需要 Python 3.11+,curl,FFmpeg 和 ffprobe:

```bash
python workloads/tua-bench/079-fix-mp3-metadata/environment/audio_inputs.py \
  --output-dir /tmp/tua079-input-check/Music \
  --cache-dir /tmp/tua079-input-check/cache
```

Dataset card 声明 Apache-2.0,但未确认各音乐录音的独立再分发许可;发布 snapshot 前需单独核对.
固定来源和许可证限制见 `environment/audio-inputs.json`.

## Historical Input Validation

2026-09-01 的三次 oracle reward=1 属于旧输入 revision,不证明旧文件含有效音频.
输入 revision 已于 2026-09-08 在 MSI 完整构建当时 `Dockerfile.effbench`,并在三个 fresh
`network:none`,2 CPU/4 GiB,no-swap container 中运行原 reference→原 Verifier,均 reward=1.
五首 baked 输入 hash,完整 decode 和空 title/artist 均通过;每轮 blank negative reward=0,
reference 写 metadata 前后五首 decoded PCM hash 均相同.这是输入编辑 reference 回归,不是
Pi Agent E2E,不回写旧 rewards,也不修订原 Verifier 的 missing-input download/metadata-only 语义.

[MSI input preflight evidence](evidence/input-preflight-20260908.json) 记录五首真实音频的
hash/decode/metadata 检查和新 helper 的 fresh/existing output validation.专属 Unit Tests
18 个通过,MSI 真实 codec Tests 4 个通过.新的完整 build 和三轮 evidence 见
[Deployment Regression](evidence/deployment-20260908-eiib2j/README.md),缓存修订前 status 为 `ready`.

MSI 正式 `effbench/tua-079-fix-mp3-metadata:dev` 已指向新 image `sha256:03bca97835ac...`.
旧 image 保留为 `effbench/tua-079-fix-mp3-metadata:before-20260908-eiib2j`,便于恢复.
本次临时 containers 已清理,未重启 Agent/LLM services 或恢复暂停实验.

专属 Tests 位于 `tests/unit/research/workload_panel/tua079/` 和
`tests/integration/workloads/tua079_audio/`,分别覆盖 fail-closed boundary 和真实 codec.

## Private Verifier Assets Revision

`tua-private-verifier-assets-v1` 仅把 Verifier 下载改为 `tests/assets/` 的固定私有缓存,
原 comparison,GT 和 reference 不变.缓存只在 Agent 结束后注入,不进入 workload image.
缺失/损坏缓存在评分前非零退出,不伪装为 task reward=0.MSI 三个 fresh containers 的
原 reference→离线 Verifier 均 reward=1,独立 baseline=0,缺失/损坏缓存均无 reward.
当前 revision `ready/3`,旧 evidence 不变;不是 Agent E2E.原 reference 阶段允许联网,
随后断网并注入 private tests;image 未改.详见 [Offline Regression](evidence/verifier-cache-20260909/README.md).
详见 [Verifier Tests](tests/README.md) 和
[Asset Preparation](../../../research/workload_panel/verifier_assets/README.md).
