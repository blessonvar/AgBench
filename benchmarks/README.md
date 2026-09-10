# Benchmark Panels

`panel-60.yaml` 定义正式 60-task panel,所有 paths 指向 `tasks/agtasks/<task-id>/task.yaml`.
`source` 和 `id` 保留原 benchmark identity,`class` 保留原 selection class.
论文八类 task category 与独立 resource profile 位于每个 task 的 `metadata.yaml`,见 [AgTasks](../tasks/agtasks/README.md).

## Schema

`schema_version: 1` 和非空 `tasks` list 为必填.每项包含 `source`,`id`,`class`,`path`.
`path` 相对 manifest 所在目录解析,必须位于 project root 内并指向有效 `task.yaml`.
重复 task path 或重复 `(source,id)` 被拒绝.自定义 panel 可使用任意 source,无需修改 Runner.
队列按 `(source,id)` 排序后使用 seed shuffle,每项执行一次.

## Quick Start

只查看构建计划,不调用 Docker:

```bash
uv run --project runner agbench panel build --selection benchmarks/panel-60.yaml --dry-run
```

构建所有 task images,不执行任务或模型调用:

```bash
uv run --project runner agbench panel build --selection benchmarks/panel-60.yaml
```

入口先验证全部 task declarations,对 image tag 去重并拒绝不同 build inputs 共用一个 tag.
构建顺序固定,复用 Docker cache;任一 image build 失败立即返回非零退出,可修复后重跑.
无需 Agent service,model profile 或 Cloud credential.并发实验命令见
[Configuration](../docs/CONFIGURATION.md#quick-start).
