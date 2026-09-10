# 6f37996b-2ac7-44b0-8e68-6d28256631b4

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:检查 finite operation table 的 commutativity.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/6f37996b-2ac7-44b0-8e68-6d28256631b4/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
