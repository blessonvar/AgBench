# 049-remove-dog-background

本 workload 从 pinned TUA-Bench package 导入.任务摘要:移除 image background 并导出 transparent PNG.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/049-remove-dog-background/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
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
