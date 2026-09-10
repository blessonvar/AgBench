# 65afbc8a-89ca-4ad5-8d62-355bb401f61d

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:沿 Excel map 路径读取目标 cell color.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/65afbc8a-89ca-4ad5-8d62-355bb401f61d/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
