# 010-pivot-product-revenue

本 workload 从 pinned TUA-Bench package 导入.任务摘要:计算 revenue 并创建 product Pivot Table.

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
首次正确权限 batch 的一轮 Verifier 下载遇到 curl TLS exit 35,返回 reward=0;后两轮通过.
保留该失败后,另启三个 fresh containers 重跑全部通过.这不是已证明的输入或评分内容错误.
完整限制,image ID,source hashes 和各轮 checks 见
[历史验证](evidence/diagnostics-validation-20260908/README.md).旧三轮 evidence 继续单独保留.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/010-pivot-product-revenue/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```

## Private Verifier Assets Revision

`tua-private-verifier-assets-v1` 仅把 Verifier 下载改为 `tests/assets/` 的固定私有缓存,
原 comparison,GT 和 reference 不变.缓存只在 Agent 结束后注入,不进入 workload image.
缺失/损坏缓存在评分前非零退出,不伪装为 task reward=0.MSI 三个 fresh containers 的
原 reference→离线 Verifier 均 reward=1,独立 baseline=0,缺失/损坏缓存均无 reward.
当前 revision `ready/3`,旧 evidence 不变;不是 Agent E2E.原 reference 阶段允许联网,
随后断网并注入 private tests;image 未改.详见 [Offline Regression](evidence/verifier-cache-20260909/README.md).
详见 [Verifier Tests](tests/README.md) 和
[Asset Preparation](../../../research/workload_panel/verifier_assets/README.md).
