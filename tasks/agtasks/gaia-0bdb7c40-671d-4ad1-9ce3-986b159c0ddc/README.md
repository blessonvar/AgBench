# 0bdb7c40-671d-4ad1-9ce3-986b159c0ddc

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:关联 frozen NASA image 和 astronaut records.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/0bdb7c40-671d-4ad1-9ce3-986b159c0ddc/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
