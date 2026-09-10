# Read Hello Two Node

Two-node smoke workload.Agent 必须调用同一个 `read` tool,并通过 required `node` argument 分别
选择 `node_1` 和 `node_2`,读取两个隔离文件后按指定顺序返回内容.

## Responsibility Boundary

本 workload 验证 multi-node routing 下的 observable result.Verifier 只比较 final
response,不会替代 Runner 对 node routing,parent-child trace 或 container isolation 的检查.
Agent 结束后,Runner 将 private tests 注入 `node_1` 并在该 container 中执行 Verifier.

## Quick Start

```bash
uv run --project runner agbench run \
  tasks/tests/read-hello-two-node/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

本地验证 Verifier:

```bash
tmp_dir="$(mktemp -d)"
printf 'h1\nh2\n' > "$tmp_dir/response.txt"
AGBENCH_FINAL_RESPONSE_PATH="$tmp_dir/response.txt" \
AGBENCH_VERIFIER_LOG_DIR="$tmp_dir/logs" \
tasks/tests/read-hello-two-node/tests/test.sh
```

## Public Entry Points

- `task.yaml`:声明两个隔离 environment nodes,工作目录和 `node_1` Verifier target.
- `instruction.md`:Agent instruction 和 result ordering.
- `.dockerignore`:排除 local environment,cache 和 private Verifier files.
- `environment/node-1/` 与 `environment/node-2/`:两个 task container images.
- `tests/test.sh`:Verifier entry point.
