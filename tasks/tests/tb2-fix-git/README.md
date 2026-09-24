# Terminal-Bench 2 Fix Git

Imported from `harbor-framework/terminal-bench-2`, commit
`69671fbaac6d67a7ef0dfec016cc38a64ef7a77c`, task `fix-git`. The upstream instruction, Git state, and
verifier assertions are retained; AgBench adds a declaration and architecture-supplied tools.

## Responsibility Boundary

The workspace is `/app/personal-site`. After Agent termination, private tests check that two stranded
changes appear in the final worktree, without prescribing a recovery procedure. Builds require GitHub
for the upstream repository; execution uses `network: none`. Verifier dependencies are preinstalled.

## Quick Start

Set `umask 0002` before running. Select the Agent/model profile and configure credentials as in the root README.

```bash
uv run --project runner agbench run \
  tasks/tests/tb2-fix-git/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

```bash
docker build \
  --file tasks/tests/tb2-fix-git/environment/workspace/Dockerfile \
  --tag agbench/tb2-fix-git:dev \
  tasks/tests/tb2-fix-git
```

## Public Entry Points

`task.yaml` is the AgBench declaration; `task.toml` and `instruction.md` retain upstream metadata and
instructions. `environment/workspace/Dockerfile` builds the task, `tests/test.sh` verifies it, and
`solution/solve.sh` is the upstream-equivalent oracle excluded from Agent-visible images. Tool
implementation and tests are documented under the selected `agents/<architecture>/mcp/`.
