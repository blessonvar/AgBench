# 050-mri-png-slices

本 workload 从 pinned TUA-Bench package 导入.任务摘要:将 axial MRI slices 导出为 PNG.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/050-mri-png-slices/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
