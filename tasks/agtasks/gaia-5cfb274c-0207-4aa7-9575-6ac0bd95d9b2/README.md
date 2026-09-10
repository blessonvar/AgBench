# 5cfb274c-0207-4aa7-9575-6ac0bd95d9b2

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:分析 spreadsheet 中 colored cells 的闭合路径.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/5cfb274c-0207-4aa7-9575-6ac0bd95d9b2/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
