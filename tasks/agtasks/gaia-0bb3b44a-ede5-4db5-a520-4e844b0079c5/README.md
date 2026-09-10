# 0bb3b44a-ede5-4db5-a520-4e844b0079c5

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:转换 Babylonian numeral.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/0bb3b44a-ede5-4db5-a520-4e844b0079c5/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
