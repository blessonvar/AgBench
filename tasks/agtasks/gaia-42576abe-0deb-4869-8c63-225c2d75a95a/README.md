# 42576abe-0deb-4869-8c63-225c2d75a95a

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:按给定 grammar 完成 translation.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/42576abe-0deb-4869-8c63-225c2d75a95a/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
