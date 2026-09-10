# Read Hello Two Node Subagents

Two-subagent smoke workload.Parent 必须通过一次 parallel `subagent` tool call 启动两个隔离的
`node-reader` children,每个 child 通过同一个 `read` tool 访问一个指定 node.

## Responsibility Boundary

本 workload 验证两个 child 的结果汇总 correctness.Runner-controlled MCP extension 将 required
reserved `node` argument 映射到对应 container.Parent 和 children 使用相同的 runtime node
configuration,且 children 不启用 Pi built-in tools.

Verifier 只比较 final response 与 private ground truth.是否确实产生一次包含两个 tasks 的 parallel
`subagent` call 应从 attempt `events.jsonl` 验证,不属于 output Verifier 的职责.

## Quick Start

该 fixture 保留旧 `node-reader` delegation instruction,仅用于实现了该协议的自定义 architecture,
不代表当前四种正式 architecture 都能满足该 mechanism.运行时显式提供对应 declaration:

```bash
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello-two-node-subagents/task.yaml \
  --agent /path/to/custom-architecture/agent.yaml --build
```

本地验证 Verifier:

```bash
tmp_dir="$(mktemp -d)"
printf 'h1\nh2\n' > "$tmp_dir/response.txt"
AGBENCH_FINAL_RESPONSE_PATH="$tmp_dir/response.txt" \
AGBENCH_VERIFIER_LOG_DIR="$tmp_dir/logs" \
tasks/tests/read-hello-two-node-subagents/tests/test.sh
```

## Public Entry Points

- `task.yaml`:声明两个隔离 nodes,工作目录和 `node_1` Verifier target.
- `instruction.md`:声明 two-child parallel delegation 和 result ordering.
- `environment/node-1/` 与 `environment/node-2/`:两个独立 task container images.
- `tests/test.sh`:Harbor-compatible Verifier entry point.

## Dependency Constraints

本 workload 不依赖其他 workload 的 files 或 images.运行时只依赖 AgBench Runner,
实现所需 delegation 协议并提供 MCP tools 的 Agent architecture 和 Docker.
