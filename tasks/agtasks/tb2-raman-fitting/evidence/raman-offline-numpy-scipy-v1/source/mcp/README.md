# Workload MCP Template

本 template 直接复用 pinned Pi `createCodingTools`,通过 MCP stdio 暴露 exact `read`,`bash`,`edit`,
`write` schema 和 execution behavior.Importer 将 source 同时复制到 workload `mcp/` 和 environment
build context,每个 workload 独立构建,不依赖 repository-level shared runtime.

Generated image 从 pinned Node builder复制Node binary,production dependencies和compiled server.
`EFFBENCH_WORKSPACE_ROOT` 由 generated Dockerfile 设置为 upstream final `WORKDIR`.
