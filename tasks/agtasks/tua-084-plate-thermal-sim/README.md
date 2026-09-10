# 084-plate-thermal-sim

本 workload 从 pinned TUA-Bench package 导入.任务摘要:运行 OpenFOAM heated-plate simulation.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/084-plate-thermal-sim/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
