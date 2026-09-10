# 50ad0280-0819-4bd9-b275-5de32d3b5bcb

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 fixed text grid 提取 sentence.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/50ad0280-0819-4bd9-b275-5de32d3b5bcb/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
