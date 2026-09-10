# 7bd855d8-463d-4ed5-93ca-5fe35145f733

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:汇总 spreadsheet 中 food sales.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/7bd855d8-463d-4ed5-93ca-5fe35145f733/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
