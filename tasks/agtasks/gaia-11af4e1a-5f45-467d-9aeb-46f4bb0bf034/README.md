# 11af4e1a-5f45-467d-9aeb-46f4bb0bf034

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 frozen BERT 和 Transformer papers 比较 encoder layers.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/11af4e1a-5f45-467d-9aeb-46f4bb0bf034/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
