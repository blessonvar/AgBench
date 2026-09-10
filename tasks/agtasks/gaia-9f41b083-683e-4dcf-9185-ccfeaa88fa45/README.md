# 9f41b083-683e-4dcf-9185-ccfeaa88fa45

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:检索 frozen IPCC report.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/9f41b083-683e-4dcf-9185-ccfeaa88fa45/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
