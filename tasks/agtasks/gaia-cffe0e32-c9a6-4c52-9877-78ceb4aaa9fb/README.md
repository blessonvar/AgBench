# cffe0e32-c9a6-4c52-9877-78ceb4aaa9fb

本 workload 从 pinned GAIA via Harbor package 导入.任务摘要:从 DOCX Secret Santa records 推断缺席 giver.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/gaia/cffe0e32-c9a6-4c52-9877-78ceb4aaa9fb/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
