# 27d5d136-8563-469e-92bf-fd103c28b57c

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:判断 proposition equivalence.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/27d5d136-8563-469e-92bf-fd103c28b57c/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
