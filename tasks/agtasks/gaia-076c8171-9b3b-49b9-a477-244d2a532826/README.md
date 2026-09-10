# 076c8171-9b3b-49b9-a477-244d2a532826

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:计算 spreadsheet vendor revenue-to-rent ratio.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/076c8171-9b3b-49b9-a477-244d2a532826/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
