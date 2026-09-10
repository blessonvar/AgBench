# 42d4198c-5895-4f0a-b0c0-424a66465d83

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:统计 frozen Wikipedia revision history.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/42d4198c-5895-4f0a-b0c0-424a66465d83/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
