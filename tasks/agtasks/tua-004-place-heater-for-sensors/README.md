# 004-place-heater-for-sensors

本 workload 从 pinned TUA-Bench package 导入.任务摘要:用 OpenFOAM 反求 heater position.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/004-place-heater-for-sensors/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
