# Task Runtime Tests

按原 benchmark 的功能边界测试 AgTasks,task 路径以稳定 AgBench ID 定位.
`conftest.py` 为历史 source evidence 提供导入记录中的原声明/Dockerfile,先校验 source/current hashes;已移除的 MCP source 通过 receipt 中按 SHA 去重的原始 blobs 验证.
Source baseline 和评分断言来自 AOC 已批准修订,不按当前文件生成预期值.
各子目录 README 说明测试范围;research preparation tooling 不随项目分发.


原 task-local MCP Tests 随实现迁移到 `tests/unit/agbench/agents/mcp/`,验证 Pi read 内容,范围,
大文本截断,绝对 task 路径,其他工具与 stdio.旧 Python fixture 的额外 cwd confinement 不属于
Pi 工具 contract,由 task container 提供隔离;task Verifier Tests 不受此迁移影响.
