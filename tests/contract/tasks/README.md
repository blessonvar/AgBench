# Task Catalog Contracts

`test_catalog.py` 验证正式任务目录与 panel 完全一致,稳定 task ID,原 benchmark identity,
论文八类数量,Terminal-Bench 2 resource profiles,以及四个 development tasks 与正式 suite 隔离.
不调用模型,Docker 或 private Verifier.

```bash
runner/.venv/bin/python -m pytest -q tests/contract/tasks
```

`test_aoc_import.py` 逐文件核验 60 个 AOC source snapshots,仅允许明确的 image/Dockerfile 命名和
architecture MCP 部署变换.移除文件必须完全属于原 active MCP 两个目录并保留原 SHA256 与去重的 source blobs,
其他 source 文件必须 byte-identical;同时验证 64 个 tasks 不再声明或打包 Agent tools.
