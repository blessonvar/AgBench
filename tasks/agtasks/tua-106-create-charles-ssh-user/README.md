# 106-create-charles-ssh-user

本 workload 从 pinned TUA-Bench package 导入.任务摘要:创建具有指定 home 和 password 的 local user.

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:Upstream Agent instruction.
- `tests/test.sh`:Upstream Harbor-compatible Verifier.
- `import-manifest.json`:Source digest,network policy 和 validation state.

## Quick Start

```bash
uv run --project runner effbench run workloads/tua-bench/106-create-charles-ssh-user/task.yaml --agent agents/pi-native/agent-qwen.yaml --build
```
