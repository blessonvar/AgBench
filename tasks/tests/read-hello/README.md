# Read Hello

Single-node smoke workload.Agent 按 instruction 使用 Pi `read` tool 在 `workspace` node 中取得
`hello.md` 内容,并原样返回.工具由所选 Agent architecture 提供,Verifier 只判断
final response,不根据 action sequence 强制 Agent 必须调用 `read`.

## Responsibility Boundary

本 workload 只验证 final response 与 private ground truth 是否一致.它不根据 tool call
sequence 判定 correctness.MCP routing,container isolation 和 timing 由 Benchmark Runner
及 integration tests 验证.Agent 结束后,Runner 将 private tests 注入 `workspace` node 并在
同一 container 中执行 Verifier.

## Quick Start

从 repository root 运行完整 attempt:

```bash
uv run --project runner agbench run \
  tasks/tests/read-hello/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

本地验证 Verifier:

```bash
tmp_dir="$(mktemp -d)"
printf 'hello tunmo\n' > "$tmp_dir/response.txt"
AGBENCH_FINAL_RESPONSE_PATH="$tmp_dir/response.txt" \
AGBENCH_VERIFIER_LOG_DIR="$tmp_dir/logs" \
tasks/tests/read-hello/tests/test.sh
```

## Public Entry Points

- `task.yaml`:声明 `workspace` environment,工作目录和 shared Verifier target.
- `instruction.md`:Agent instruction.
- `.dockerignore`:排除 local environment,cache 和 private Verifier files.
- `environment/workspace/Dockerfile`:Task container image.
- `tests/test.sh`:Verifier entry point.
