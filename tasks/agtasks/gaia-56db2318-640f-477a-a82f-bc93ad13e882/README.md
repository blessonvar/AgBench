# 56db2318-640f-477a-a82f-bc93ad13e882

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:搜索 checksum weight 和 transposed columns.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/56db2318-640f-477a-a82f-bc93ad13e882/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
