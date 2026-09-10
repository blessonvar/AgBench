# AgTasks

论文正式 suite 的 60 个任务直接存放在 `<task-id>/`,不按来源 benchmark 分目录.
目录名等于 `task.yaml.id`,沿用已有稳定 ID,例如 `gaia-<uuid>`,`tua-010-pivot-product-revenue`,
`tb2-qemu-startup`.这些前缀属于已有 ID,来源以 metadata 为准,不依赖解析目录名.

## Quick Start

```bash
uv run --project runner agbench panel build --selection benchmarks/panel-60.yaml --dry-run
```

从 repository root 执行.正式运行和角色选择见 [Configuration](../../docs/CONFIGURATION.md).

## Metadata Schema

每个目录的 `metadata.yaml` 使用 `schema_version: 1`:

| Field | Meaning |
| --- | --- |
| `id` | AgBench task ID,必须等于 `task.yaml.id` 和目录名 |
| `source.benchmark` | 原来源标识:`gaia`,`tua_bench`,`terminal_bench_2` |
| `source.task_id` | 原 benchmark task ID,与 panel 的 `id` 一致 |
| `source.provenance` | 本目录 `import-manifest.json`,保留 upstream revision,digest 和验证记录 |
| `category` | 对应论文 Table 1 的八类任务之一 |
| `selection_class` | 保留原 panel `class`,不因迁移改变已有 selection semantics |
| `resource_profile` | 已有资源分类,未分类时为 `null`;不表示零资源需求 |

`metadata.yaml` 用于 catalog 和分析,不加入 Agent instruction,也不改变 Runner execution Schema.
新增或替换正式任务时,同步 panel 和 metadata;契约测试验证二者一致及 task ID 唯一.

## Paper Categories

| Category ID | Paper label | Count |
| --- | --- | ---: |
| local_file_analysis | Local-file analysis | 12 |
| information_retrieval | Information retrieval | 10 |
| calculation_tool_use | Calculation & tool use | 8 |
| office_productivity | Office productivity | 8 |
| multimedia_processing | Multimedia processing | 4 |
| scientific_engineering_computing | Scientific & engineering computing | 4 |
| system_software_operations | System & software operations | 2 |
| complex_terminal_problem_solving | Complex terminal problem solving | 12 |

分类对应用户提供的论文 Table 1,共 60 个任务.Terminal-Bench 2 的 12 个任务属于同一 task category,
另按 `cpu_heavy`,`io_heavy`,`memory_heavy`,`mixed_long_horizon` 各 3 个记录 resource profile.
GAIA 和 TUA-Bench 的 `resource_profile` 为 `null`,不从任务描述推测资源类型.

## Provenance And Validation

来源比例保持 GAIA 30,TUA-Bench 18,Terminal-Bench 2 12.上游说明和许可见 [Sources](SOURCES.md).
现有 readiness,阻塞项和历史 evidence 见 [Catalog](../CATALOG.md) 及各 task README/import manifest.
目录和 metadata 完整不表示所有任务已通过新的 container 或 model validation.

## AOC Source Snapshot

当前 60 项已同步 AOC 更新后的正式任务,source status 为 60/60 `ready`.
[aoc-import.json](aoc-import.json) 记录实际 working-tree 文件哈希和有限的 AgBench 打包变换,
并保留原声明/Dockerfile 文本供历史 evidence 验证.来源检查不等同于 AgBench 新 image 的 E2E.
详见 [Import Boundary](../CATALOG.md#agbench-import-boundary),修订与保留限制见
[Workload Repairs](../../docs/WORKLOAD-REPAIRS.md).


## Architecture MCP Migration

当前部署 revision 为 `architecture-mcp-v1`.通用工具归属 `agents/<architecture>/mcp/`,
60 个 task 不再保留 `mcp/` 或 `environment/.effbench-mcp/` 副本.
`aoc-import.json` 的 `removed_files` 保存每个移除文件的 source SHA256,`removed_source_blobs`
按 SHA 去重保留原始文本以复核历史 evidence;这些文本不参与运行或构建.`packaging_changes`
保留原 `task.yaml`/Dockerfile 文本和前后 hashes.原 Node.js 可用能力保留为独立 image COPY,
不依赖 MCP build stage.任务内容和历史 source evidence 保持原文,source `ready` 不替代新部署验证.
各 task README 的历史 Effbench 命令用于来源说明;当前启动入口使用本页 Quick Start 和项目 Configuration.
