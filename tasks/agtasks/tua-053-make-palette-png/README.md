# 053-make-palette-png

本 workload 从 pinned TUA-Bench package 导入.任务摘要:转换为 palette-based PNG 并保持 visual appearance.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/053-make-palette-png/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
