# 389793a7-ca17-4e82-81cb-2b3a2391b4b9

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 road layout text 计算最少 cell towers.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/389793a7-ca17-4e82-81cb-2b3a2391b4b9/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
