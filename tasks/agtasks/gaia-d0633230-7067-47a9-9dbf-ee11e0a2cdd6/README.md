# d0633230-7067-47a9-9dbf-ee11e0a2cdd6

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:检索 frozen scikit-learn changelog.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/d0633230-7067-47a9-9dbf-ee11e0a2cdd6/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
