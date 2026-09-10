# 14569e28-c88c-43e4-8c32-097d35b9a67d

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:修复并执行 Unlambda expression.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/14569e28-c88c-43e4-8c32-097d35b9a67d/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
