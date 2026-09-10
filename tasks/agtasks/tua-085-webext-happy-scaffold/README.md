# 085-webext-happy-scaffold

本 workload 从 pinned TUA-Bench package 导入.任务摘要:创建 unpacked browser extension scaffold.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Historical Diagnostic Validation

原评分条件保持不变.新增 private diagnostics 写入 `/logs/verifier/checks.json`,记录首个比较
差异,实际比较输入的 size/SHA256 和原 metric score;细节见 [Verifier Tests](tests/README.md).
日志失败不得改变 reward,也不向 Agent 暴露 private GT.

现有 `solution/` 属于 upstream gold acceptance,不是从公开输入执行完整操作的 solution-path
validation.2026-09-08 在 MSI 对当时 Dockerfile/context 执行 cached build,检查 Office input
完整解码(085 无现成输出输入),MCP executable 和 private-tests 隔离,再用 fresh containers
验证:未求解 baseline reward=0,原 reference→当时 Verifier 3/3 reward=1.缓存修订前 revision 为 `ready`.
未修改 instruction,GT,reference 或评分语义,未运行 Agent/LLM.

当时 Verifier 和 reference 从 Hugging Face 下载 upstream gold,不保证 offline 或网络稳定性.
完整限制,image ID,source hashes 和各轮 checks 见
[历史验证](evidence/diagnostics-validation-20260908/README.md).旧三轮 evidence 继续单独保留.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/085-webext-happy-scaffold/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Private Verifier Assets Revision

`tua-private-verifier-assets-v1` 仅把 Verifier 下载改为 `tests/assets/` 的固定私有缓存,
原 comparison,GT 和 reference 不变.缓存只在 Agent 结束后注入,不进入 workload image.
缺失/损坏缓存在评分前非零退出,不伪装为 task reward=0.MSI 三个 fresh containers 的
原 reference→离线 Verifier 均 reward=1,独立 baseline=0,缺失/损坏缓存均无 reward.
该旧 cache revision 曾为 `ready/3`,不证明缓存内容正确;不是 Agent E2E.原 reference 阶段允许联网,
随后断网并注入 private tests;image 未改.详见 [Offline Regression](evidence/verifier-cache-20260909/README.md).
详见 [Verifier Tests](tests/README.md) 和
[Asset Preparation](../../../research/workload_panel/verifier_assets/README.md).

## JS Gold Repair

`tua085-js-gold-v1` 将两份误存的 Drive warning HTML 替换为从原 Google Drive IDs 恢复的
77/57 bytes JS,与官方模板逐 byte 一致.原 exact URL 只作为检索 key,manifest 明确记录真实
Drive 来源及旧 HF provenance,不声称修复后的 bytes 来自旧 HF blob.
题面,image,manifest rules,四个 text comparisons 和评分聚合不变,历史 reward 不回写.
旧 warning blobs 保留但不再被 active manifest 引用.

Reference 只将 `fetch` 改为读取独立 `solution/assets/`,四份文件均固定 size/SHA256;
原代码保存在 `solution/solve.upstream.py`.它仍是 `gold_acceptance`,不是实际网站操作.
`solution/` 和 `tests/` 不进入 Agent image;两者可分别移动且不依赖 `/tmp` 或外部目录.
修复来源与验证边界见 [JS Gold Evidence](evidence/js-gold-v1/README.md).
新 revision 已在 MSI 完成三轮离线 reference→Verifier,均 reward=1;未求解 baseline 和两个
旧 HTML 输出均 reward=0,缺失/损坏缓存 exit=2 且无 reward.当前 `ready/3`,不是 Agent E2E.
本次只在 MSI 隔离副本验证,未覆盖 MSI 正式 workload 目录;image 和历史结果不变.
