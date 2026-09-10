# a3fbeb63-0e8c-4a11-bff6-0e3b484c3e9c

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:统计 PowerPoint 中提到 crustaceans 的 slides.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/a3fbeb63-0e8c-4a11-bff6-0e3b484c3e9c/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
