# Terminal-Bench 2 Fix Git

本 workload 移植自 [`harbor-framework/terminal-bench-2`](https://github.com/harbor-framework/terminal-bench-2) pinned commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c` 中的 `fix-git`.它保留 upstream instruction,Git state construction 和 Verifier assertions,并增加 AgBench declaration.工具由所选 Agent architecture 提供.

## Responsibility Boundary

Agent 通过所选 architecture 的工具操作 task environment,默认工作目录为 `/app/personal-site`.Runner 在 Agent 结束后注入 private `tests/`,Verifier 只判断两个 stranded changes 是否出现在 final worktree,不约束 Agent 使用哪一种 Git recovery procedure.

Environment build 需要访问 GitHub 以取得 upstream personal-site repository.Agent runtime 使用 `network: none`.Verifier dependencies 在 image build 时预装,Verifier phase 不需要 network.

## Quick Start

从 repository root 运行完整 attempt:

```bash
uv run --project runner agbench run \
  tasks/tests/tb2-fix-git/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

如果 Pi 没有 configured default model,增加 `--model <model-name>`,并确保对应 provider credential 已配置.

单独构建 environment image:

```bash
docker build \
  --file tasks/tests/tb2-fix-git/environment/workspace/Dockerfile \
  --tag agbench/tb2-fix-git:dev \
  tasks/tests/tb2-fix-git
```

工具实现与 Tests 见所选 `agents/<architecture>/mcp/README.md`.

## Public Entry Points

- `task.yaml`:AgBench workload declaration.
- `task.toml`:保留的 upstream Harbor metadata.
- `instruction.md`:保留的 upstream Agent instruction.
- `environment/workspace/Dockerfile`:Git task environment image.
- `tests/test.sh`:Harbor-compatible Verifier entry point.
- `solution/solve.sh`:upstream-equivalent oracle,不会被复制进 task image.
