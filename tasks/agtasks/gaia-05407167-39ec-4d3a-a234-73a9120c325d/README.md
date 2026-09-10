# 05407167-39ec-4d3a-a234-73a9120c325d

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:检索 frozen Replit VSCode blog artifact.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/05407167-39ec-4d3a-a234-73a9120c325d/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
