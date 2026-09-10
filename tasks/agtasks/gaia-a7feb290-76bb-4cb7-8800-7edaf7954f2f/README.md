# a7feb290-76bb-4cb7-8800-7edaf7954f2f

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:分析 frozen arXiv January 2020 listing.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/a7feb290-76bb-4cb7-8800-7edaf7954f2f/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
