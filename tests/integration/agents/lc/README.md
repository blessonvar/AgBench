# LC Session Integration Tests

真实 pinned Pi RPC process 加载 LC Local controller 和 Specialist,通过独立 stdio MCP process 读写和发布文件.
Provider 使用 scripted Local/Cloud fixtures,不调用实际模型或网络 API.

## Quick Start

```bash
pnpm install --frozen-lockfile
node --experimental-strip-types --test tests/integration/agents/lc/session.test.mts
```

- `session.test.mts`: 零求助,question-only 请求,超过两次的纯澄清同 issue 复用,过期 consultation 拒绝,同 task 不同问题 process/context 复用,候选文件精确内容与 receipts,
  独立交接无额外 provider request,权限与 Cloud mixed handoff batch,缺失报告恢复,取消传播和 process cleanup.
  真实 Local Pi 覆盖首轮直接执行并零 Cloud 完成,手动咨询,各类 `length` 强制 review 后的同次执行恢复,
  MCP failed check 与 exit-zero semantic failure 显式报告,review 后同批工具拒绝,usage 记账和 review failure 终止,
  以及 terminal error/aborted 不恢复.
  小 context 的真实 Pi 回归覆盖 text/tool-call truncation 后 review 与实际 compaction 重叠,最后恢复执行;
  验证原始截断调用可追溯且不会执行,usage 不重复计数.
  Compaction 失败时停止恢复,不会重复请求 Local 或 Cloud.
  同时覆盖 `write` 与 `consult_cloud` 的两种同批顺序,验证串行执行,文件写入和下一轮同时收到两项成功结果.
- `fixtures/scripted.ts`: 确定性 Local/Cloud responses,request/context/PID 记录,真实 LC MCP stdio connections,
  支持逐轮 usage 和 terminal stop fixtures,可取消等待,候选文件 publisher 与 check connection 注入.
  小 context 配置和确定性 summarization response 用于真实 compaction 边界测试.
  Cloud 额外注册隐藏工具用于验证角色 guard.
- `fixtures/local-scripted.ts`: 选择 Local fixture,加载真实 LC controller 并按需启动 Cloud RPC process.

Session 测试注入 publisher/check connection,使用真实 LC publisher receipt 校验,run_check helper 及 MCP server.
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

可选交付前咨询复用真实 Cloud process/history;Local 随后直接结束,不会被追加强制 review.
压缩测试用 provider gates 验证两种完成顺序,Cloud 等待 compaction 启动,Local 的下一请求必须晚于两者完成.
Scripted provider 遵守 AbortSignal,记录实际 request/response 顺序,不将取消后的调用伪装成模型请求.
