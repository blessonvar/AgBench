# CL MCP

此 package 独立定义 CL 的 task tools,不导入其他 architecture 的实现.角色权限由 architecture controller 限制.
`server.mjs` 通过 `createPiToolRegistry`,`listMcpTools`,`callPiTool`,`createMcpServer` 暴露 Pi 到 MCP 的适配入口.
Pi 和 MCP SDK 版本由本目录 `package.json` 固定,workspace lockfile 锁定传递依赖.
`package-bundle.mjs /absolute/path` 复制 frozen install 的闭包并重建直接依赖链接,不重新解析版本.

## Quick Start

从项目根目录安装依赖后,可在临时 workspace 启动 stdio server:

```bash
AGBENCH_WORKSPACE_ROOT=/tmp PI_OFFLINE=1 pnpm --dir agents/cl/mcp start
```

手动启动需 Node.js 24 和 PATH 中的 `rg`,`fd` 或 `fdfind`.标准构建无需在 task image 安装这些依赖:

```bash
docker build -f agents/cl/mcp/Dockerfile -t agbench/cl-mcp:dev .
# 同时构建 Agent image 和所有 architecture MCP images:
pnpm --dir runtime/pi image:build
```

## Bundle Contract

`../agent.yaml` 声明 image,bundle_path,command 和 tools.对应 Schema 见 `docs/CONFIGURATION.md`.
Runner 提取 image 中的 `/opt/agbench/mcp`,只读挂载到每个 task node,设置 workspace cwd,
`AGBENCH_WORKSPACE_ROOT`,`PI_OFFLINE=1` 和包含 bundle `bin/` 的 PATH,执行 `bin/serve`.

Bundle 包含 Node.js 24,`rg`,`fd`,dynamic loader 和依赖库.它依赖同 CPU architecture 的 Linux
和 task 中的 `/bin/sh`,`bash`,不支持 Windows 或 musl-only task images.它不包含 task 数据或 Verifier.
`run-tool.sh` 只为三个 bundled binaries 设置 loader library path,不会改变 task commands 的动态库环境.

七个工具为 `read/bash/edit/write/ls/find/grep`.参数和行为复用 Pi,包括范围读取,输出截断和 cancellation.
Workspace root 只决定相对路径解析,不是文件访问 sandbox;实际文件权限由 task container 隔离.
协作工具由 architecture extension 注册,不属于本 MCP server.
