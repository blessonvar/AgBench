# LC Session Integration Tests

真实 pinned Pi RPC process 加载 LC Specialist,通过独立 stdio MCP process 读取和发布文件.
Provider 使用 scripted Cloud fixture,不调用实际模型或网络 API.

## Quick Start

```bash
pnpm install --frozen-lockfile
node --experimental-strip-types --test tests/integration/agents/lc/session.test.mts
```

- `session.test.mts`: 零求助,超过两次的同 issue 复用,新 issue process/context 隔离,候选文件精确内容与 receipts,
  独立交接无额外 provider request,权限与 mixed batch,缺失报告恢复,取消传播和 process cleanup.
- `fixtures/scripted.ts`: 确定性 Cloud responses,request/context/PID 记录,真实 LC MCP stdio connections,
  可取消等待 fixture 和候选文件 publisher 注入.额外注册隐藏工具用于验证角色 guard.

Session 测试只注入 publisher transport,使用真实 LC publisher receipt 校验及 MCP server.
`gateway.test.mts` 另用真实 Agent image 内的 Pi extension loading 和默认 publisher,经 Unix socket gateway
路由至两个独立 Ubuntu task containers,验证 production bridge,精确文件内容,重连读取和不改写 task outputs.
MCP bundle 的独立容器部署边界另见 [MCP Bundle Integration Tests](../mcp/README.md).
测试不验证模型生成质量或实验性能.

## Agent Image

使用重建后的 Agent image 运行同一套验证,仅挂载 Tests:

```bash
pnpm --dir runtime/pi image:build
docker run --rm --init --network none \
  --mount "type=bind,source=$PWD/tests/integration/agents/lc,target=/opt/agbench/tests/integration/agents/lc,readonly" \
  agbench/pi:dev node --experimental-strip-types --test tests/integration/agents/lc/session.test.mts
```

## Production Gateway

构建 Agent 与 LC MCP images 后显式运行,需要 Docker 和本地 Ubuntu task image:

```bash
AGBENCH_LC_GATEWAY_INTEGRATION=1 node --experimental-strip-types --test \
  tests/integration/agents/lc/gateway.test.mts
```

可用 `AGBENCH_PI_IMAGE`,`AGBENCH_LC_MCP_BUNDLE_IMAGE`,`AGBENCH_MCP_TASK_IMAGE` 选择已构建 images.
未启用环境变量时该 Test 为 skipped,不会启动 Docker containers.测试在 extension 加载时执行真实发布,
在任何模型请求前退出,不调用模型 provider.
