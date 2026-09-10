# Architecture MCP Tests

- `server.test.mts`: 对四个 architecture 验证独立 inventory,LC 内部 publisher 声明,read 内容与范围,task 绝对路径,
  大文本截断,image content,write/edit/bash/ls,错误,cancellation 和真实 MCP stdio.
- `publisher.test.mts`: 验证 LC artifact byte/hash,名称边界及超过原大小配额的精确发布,workspace/symlink 隔离,
  cancellation 后清理,以及跨真实 MCP stdio connection 的文件存活与读取.
- `package-bundle.test.mts`: 验证 frozen dependency closure 搬迁后所有直接依赖仍可解析,不依赖原 workspace.
- `build-images.test.mts`: 验证新 architecture 自动发现,共享 Agent image 去重和冲突拒绝.

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/mcp/*.test.mts
```

Tools 复用 Pi 语义: workspace 是 cwd,不是 filesystem sandbox;task container 定义权限边界.
`find/grep` 的外部 binaries 由 MCP bundle 提供,它们的实际执行需要在 bundle Docker 验证中检查.
