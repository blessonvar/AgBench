# CL Session Integration Tests

通过真实 pinned Pi RPC process 和 `createPersistentChild` 执行 CL controller 与 Local Executor.
Provider 使用显式注入的 scripted fixture,不调用 local/cloud model,不需要 Docker.

## Quick Start

```bash
pnpm install --frozen-lockfile
node --experimental-strip-types --test tests/integration/agents/cl/session.test.mts
```

- `session.test.mts`: 两阶段共用一个 process/context,保留 report tool result,交接后无多余 provider request,
  混合 report batch 无文件副作用,无报告的 assistant stop 不能成功,外部取消传播到运行中的工具并清理 process.
- `fixtures/scripted.ts`: 提供确定的 provider responses,记录 request context 和 PID,注册真实临时文件读写及可取消的等待工具.
  故意注册额外递归工具,用于验证 Executor 只向 Local 开放七个环境工具和 `report_stage`.

Fixture MCP node 只描述临时 task identity;本目录不测试 gateway,container isolation 或模型生成质量.
这些边界分别由 MCP Integration Tests 和正式实验验证.

## Agent Image

从 repository root 构建后,仅挂载 Tests,用实际 image 内的 Node/Pi/architecture source 运行同一验证:

```bash
pnpm --dir runtime/pi image:build
docker run --rm --init --network none \
  --mount "type=bind,source=$PWD/tests/integration/agents/cl,target=/opt/agbench/tests/integration/agents/cl,readonly" \
  agbench/pi:dev node --experimental-strip-types --test tests/integration/agents/cl/session.test.mts
```

## Serving Schema

`serving-schema.test.mts` 向真实 local serving 发送一个 1-token 请求,验证 CL report_stage Schema
能够通过服务端 grammar 编译.没有指定 endpoint 和 model 时跳过,不调用 Cloud.
字符串上限的执行边界由 CL protocol Unit Tests 单独验证.

```bash
AGBENCH_TEST_LLAMA_BASE_URL=http://127.0.0.1:8080/v1 \
AGBENCH_TEST_LLAMA_MODEL=Qwen3.8-27B-UD-Q6_K_L \
node --experimental-strip-types --test tests/integration/agents/cl/serving-schema.test.mts
```
