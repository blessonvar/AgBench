# Terminal-Bench 2 qemu-startup

本 task 来自 `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c`.
原始题面,QEMU/Alpine 环境要求,solution 和 Verifier assertions 保留 upstream 语义.
AgBench adapter 负责构建兼容性及预装 Verifier dependencies;task tools 由所选 architecture 提供.

## Quick Start

从项目根目录构建环境:

```bash
docker build --no-cache \
  -f tasks/agtasks/tb2-qemu-startup/environment/Dockerfile.agbench \
  -t agbench/tb2-qemu-startup:dev \
  tasks/agtasks/tb2-qemu-startup/environment
```

准备 Agent/MCP images 和 cloud credential 后运行:

```bash
uv run --env-file .env --project runner agbench run \
  tasks/agtasks/tb2-qemu-startup/task.yaml --agent agents/sc/agent.yaml
```

## Build Compatibility

Bullseye security feed 已停止更新.在第一次 `apt-get update` 前,adapter 将该 source 固定到
Debian snapshot `20260831T235959Z`,仅对这个历史 source 设置 `check-valid-until=no`.
APT signature verification 保留,不使用 `trusted=yes` 或全局关闭认证.
后续 apt updates 均使用这一配置,不依赖其他机器已有的 Docker layers 或 apt 索引.

此修复保留 Bullseye 和 upstream package selection,不升级发行版或改变评分逻辑.
原始 `environment/Dockerfile` 不修改.构建仍需访问 Debian/Alpine/Python 下载源;
本修复仅固定 security feed,不等同于所有镜像和依赖均已完全锁定.

## Public Entry Points

- `task.yaml`:AgBench task declaration,单个 `/app` workspace,Agent phase 使用 `network: none`.
- `environment/Dockerfile.agbench`:实际使用的构建入口;包含 source 修复和 Verifier dependencies.
- `environment/Dockerfile`:保留的 upstream Dockerfile.
- `tests/test.sh`:离线执行原 assertions,输出 Harbor-compatible reward.
- `tests/test.upstream.sh`:保留的 upstream bootstrap.
- `import-manifest.json`,`metadata.yaml`:导入 provenance 和任务元信息.

构建成功只证明环境准备完成;任务 correctness 仍由未修改的 Verifier 判断.
