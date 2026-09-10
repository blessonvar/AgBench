# Tasks

| Directory | Purpose |
| --- | --- |
| [agtasks/](agtasks/README.md) | 论文正式 60-task suite,按稳定 task ID 扁平存放 |
| [tests/](tests/README.md) | Runner smoke 和 mechanism development tasks,不计入正式 panel |

## Quick Start

```bash
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml --build
uv run --project runner agbench panel build --dry-run
```

正式选择由 [panel-60.yaml](../benchmarks/panel-60.yaml) 定义,来源与历史 validation state 见
[Catalog](CATALOG.md).`tasks/tests/` 是可执行 benchmark fixtures,项目软件 Tests 位于根目录 `tests/`.

## Public Entry Points

每个 task 目录包含 `task.yaml`,`instruction.md`,`environment/` 和 `tests/test.sh`.
正式 task 另有 `metadata.yaml`,记录论文分类和来源;`import-manifest.json` 保留详细 provenance.
Runner 入口为 `agbench_runner.workload.load_workload`,`task.yaml` Schema 由该模块验证.

Task 定义输入,environment nodes,workspace 和 Harbor-compatible Verifier;Agent architecture 提供 MCP tools,Runner 负责连接,隔离和生命周期.
Agent 只能访问 instruction 和 environment 暴露的资源,不能访问 private Verifier 或 ground truth.
`verifier.node` 必须引用 declared node.执行结束后 Runner 注入 private `tests/`,执行 `/tests/test.sh`,
从 `/logs/verifier/reward.txt` 读取 reward.Environment image 不得包含 tests,ground truth 或 solution.
Architecture MCP 迁移保留 task ID,instruction,数据和评分规则;task image 不再构建 MCP server.

## Environment Contract

`task.yaml` 使用 `schema_version: 2`,不声明 `tools` 或 node `mcp`:

```yaml
schema_version: 2
id: read-hello
instruction: instruction.md
environments:
  workspace:
    description: 包含任务输入文件.
    workspace: /workspace
    image: agbench/read-hello:dev
    network: none
    build:
      context: .
      dockerfile: environment/workspace/Dockerfile
verifier:
  node: workspace
```

`workspace` 是 container 内的绝对工作目录,必须在 image 中存在.它决定工具的 cwd 和相对路径,
不构成 filesystem sandbox.工具由所选 `agents/<architecture>/mcp/` 提供,Runner 将 bundle
只读挂载到 task node 并启动 MCP server;task image 保留任务自身依赖,不复制 MCP 源码或安装 MCP package.
原 source 迁移的可审计差异见 [Import Boundary](CATALOG.md#agbench-import-boundary).
