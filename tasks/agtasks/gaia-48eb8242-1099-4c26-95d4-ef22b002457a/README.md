# 48eb8242-1099-4c26-95d4-ef22b002457a

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:查询 frozen USGS nonindigenous species data.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/48eb8242-1099-4c26-95d4-ef22b002457a/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
