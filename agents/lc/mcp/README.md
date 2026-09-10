# LC MCP

此 package 独立定义 LC 的 task tools,不导入其他 architecture 的实现.角色权限由 architecture controller 限制.
`server.mjs` 通过 `createPiToolRegistry`,`listMcpTools`,`callPiTool`,`createMcpServer` 暴露 Pi 到 MCP 的适配入口.
Pi 和 MCP SDK 版本由本目录 `package.json` 固定,workspace lockfile 锁定传递依赖.
`package-bundle.mjs /absolute/path` 复制 frozen install 的闭包并重建直接依赖链接,不重新解析版本.

## Quick Start

从项目根目录安装依赖后,可在临时 workspace 启动 stdio server:

```bash
AGBENCH_WORKSPACE_ROOT=/tmp PI_OFFLINE=1 pnpm --dir agents/lc/mcp start
```

手动启动需 Node.js 24 和 PATH 中的 `rg`,`fd` 或 `fdfind`.标准构建无需在 task image 安装这些依赖:

```bash
docker build -f agents/lc/mcp/Dockerfile -t agbench/lc-mcp:dev .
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
LC 另外声明内部 `publish_help_artifacts`,由 Cloud extension 的 `submit_help` 调用,不直接暴露给角色模型.
输入为 `files: [{name,content}]`,仅接受 1..16 个 ASCII basename 文件,每文件最多 1 MiB UTF-8 bytes,
总计最多 4 MiB.不允许指定目录或覆盖路径.返回 text JSON `artifacts: [{path,name,bytes,sha256}]`.
Schema 和运行时校验位于 `publisher.mjs:createArtifactPublisher`.

Publisher 在 task container 的 `os.tmpdir()` 下分配独立目录,以 exclusive/no-follow 方式创建文件.
该 temporary root 必须位于 workspace 和 `/tests`,`/logs` 之外,否则拒绝发布;例如 workspace 为 `/tmp`
且 temporary root 也是 `/tmp` 时,普通 Pi tools 仍可使用,artifact publication 会失败.
失败或 cancellation 会删除本次未完成的目录.成功文件跨 MCP connection 保留,随 task container 清理,
不会自动复制到 task 输出或 private Verifier 目录.文件引用只在当前 task 生命周期有效.
