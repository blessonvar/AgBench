# cf106601-ab4f-4af9-b045-5295fe67b37d

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 frozen Olympics dataset 找最小 delegation.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/cf106601-ab4f-4af9-b045-5295fe67b37d/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
