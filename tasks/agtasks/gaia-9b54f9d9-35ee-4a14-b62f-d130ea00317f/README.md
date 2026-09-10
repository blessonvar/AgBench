# 9b54f9d9-35ee-4a14-b62f-d130ea00317f

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:关联 ZIP 中 XML 和 spreadsheet records.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/9b54f9d9-35ee-4a14-b62f-d130ea00317f/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
