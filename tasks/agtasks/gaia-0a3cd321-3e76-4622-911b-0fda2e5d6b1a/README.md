# 0a3cd321-3e76-4622-911b-0fda2e5d6b1a

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:查询 frozen World Bank gross-savings data.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/0a3cd321-3e76-4622-911b-0fda2e5d6b1a/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
