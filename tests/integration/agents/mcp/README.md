# Architecture MCP Bundle Integration

`bundle.test.mts` 从实际 CL MCP image 提取 bundle,只读挂载到原生 Ubuntu 22.04 container,
在 non-root 和 `--network none` 下验证七个工具,image read 和 task 文件修改.基础环境没有 Node/rg/fd,
因此该 Test 验证 bundle 的动态库闭包和跨 glibc 版本执行,不是复用 Agent image 的依赖.

```bash
docker build -f agents/cl/mcp/Dockerfile -t agbench/cl-mcp:dev .
docker pull ubuntu:22.04
node --experimental-strip-types --test tests/integration/agents/mcp/bundle.test.mts
```

可通过 `AGBENCH_MCP_BUNDLE_IMAGE` 和 `AGBENCH_MCP_TASK_IMAGE` 指定已构建 images.
Test 不调用模型,只创建临时 container/workspace,结束后清理.
Runner 的真实多 node gateway 和 cancellation 验证位于 `tests/integration/runner/mcp_gateway/`.

- `lc-artifacts.test.mts`: 使用真实 LC bundle 和独立 task container,验证 artifact bytes/hash,
  MCP reconnect 后读取,以及 task 输出与 private Verifier 目录不受影响.先构建 `agbench/lc-mcp:dev`,
  可用 `AGBENCH_LC_MCP_BUNDLE_IMAGE` 覆盖 image.执行:

```bash
node --experimental-strip-types --test tests/integration/agents/mcp/lc-artifacts.test.mts
```
