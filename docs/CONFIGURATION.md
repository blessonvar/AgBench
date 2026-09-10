# Configuration

## Three Layers

| Layer | Entry | Responsibility |
| --- | --- | --- |
| Model profile | `agbench.toml` -> `models/*.yaml` | local/cloud 模型,context,reasoning,compatibility 和 GGUF files |
| Device environment | `services/llama-cpp/device.env` | 模型根目录,KV pool,slots,GPU 和 endpoint |
| Agent declaration | `agents/**/*.yaml` | `local`/`cloud` 角色引用,组织策略,Agent runtime 和 MCP 工具包 |

四种正式组织只引用角色,不包含 model alias,compatibility 或 thinking 参数.
Loader 将 profile 解析为具体 model selector 和 adapter environment;local parent 与 child 自动一致.
解析后的 model 和 static metadata 进入 Agent service fingerprint.更换 profile 后需重建匹配的 Agent service.

## Quick Start

创建本机配置.示例通过 `LLAMA_MODEL_ROOT=.data/models` 指定模型目录,可修改为其他路径.所有 CLI 入口自动读取该文件:

```bash
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
```

准备模型并启动服务:

```bash
uv run models/download.py
uv run --project runner agbench serving config --backend cuda
uv run --project runner agbench serving up --backend cuda
```

AMD 使用 `--backend vulkan`.上述步骤不安装 Host driver.服务健康后再执行任务.
使用外部服务时可以跳过 serving,在设备文件中设置 `LOCAL_LLM_BASE_URL`.

构建 Agent 与 MCP images 后运行 Single-Local smoke,不再通过 uv 加载 device env:

```bash
pnpm --dir runtime/pi image:build
uv run --project runner agbench run tasks/tests/read-hello/task.yaml \
  --agent agents/sl/agent.yaml --build
```

完整 panel 准备和实验:

```bash
uv run --project runner agbench panel build --dry-run
uv run --project runner agbench panel build
uv run --project runner agbench agent-service start \
  --agent agents/sl/agent.yaml
uv run --project runner agbench experiment run \
  --experiment-id single-local-c1 --agent agents/sl/agent.yaml \
  --output-directory results/single-local-c1 --concurrency 1 --seed 42 --timeout 7200
```

`panel build` 默认使用 `benchmarks/panel-60.yaml`,仅构建 task images,不运行 Agent 或 Verifier.
它先检查全部任务与同名 image 的构建输入,顺序构建并复用 Docker cache,失败即停止.
其他 panel 使用 `--selection PATH`.任务调度并发仍由 `experiment run --concurrency` 指定.

## Device Loading

`run`,`experiment`,`agent-service`,`serving`,`resources`,`panel` 使用同一解析器和默认文件.
`--device-env PATH` 可放在 subcommand 前或后,路径相对 project root:

```bash
uv run --project runner agbench run tasks/tests/read-hello/task.yaml \
  --agent agents/sl/agent.yaml --device-env devices/custom.env
```

优先级为显式文件或默认文件中的值,然后代码默认值.Host 同名设备变量不会覆盖所选文件.
未填写 endpoint 时从 `LLAMA_PORT` 推导 `http://127.0.0.1:<port>/v1`.
默认文件不存在时 cloud-only,资源查询和 panel build 仍可使用;运行 local Agent 或启动 local Agent
service 时会提示准备设备文件.显式指定的文件不存在时始终报错.

Cloud credential 仍单独通过 Host environment 或 `uv run --env-file .env` 提供,
不写进 device.env.模型下载独立脚本也复用同一设备解析器.
切换 profile/device 后重新创建对应 serving 和 Agent service.

## Device Variables

- `LLAMA_MODEL_ROOT`:模型目录,示例值为 `.data/models`;相对路径按项目根目录解析,也支持绝对路径.代码没有回退值.只读挂载为 `/models`.
- `LLAMA_CTX_SIZE`:shared KV pool capacity;未设置时 CUDA=65536,Vulkan=524288 (8 * 65536).独立于 profile 中每个 Agent 的 context limit.设备文件中的显式值覆盖 backend 默认值.
- `LLAMA_PARALLEL`:slots,两个 backend 未设置时均为 8.
- `LLAMA_CACHE_TYPE_K`,`LLAMA_CACHE_TYPE_V`:KV precision,默认 q8_0.
- `LLAMA_BATCH_SIZE`,`LLAMA_UBATCH_SIZE`,`LLAMA_GPU_LAYERS`,`LLAMA_FLASH_ATTN`,`LLAMA_FIT`:serving 执行参数.
- `LLAMA_PORT`,`LOCAL_LLM_BASE_URL`:Host port 与 Agent endpoint;endpoint 可省略,默认从 port 推导;远端服务才需要显式设置.
- `CUDA_DOCKER_ARCH`,`LLAMA_RENDER_DEVICE`:平台构建或设备参数.

Device file 使用单行 `NAME=value`,可含空行和注释,带空格值需要引号;不展开 shell 变量,重复 key 被拒绝.仅接受上述 keys.
模型参数不能放在此文件;serving CLI 从 profile 注入并覆盖 Host 的旧模型变量.
Secrets 不放在 device file 或 profile,两者中的非敏感配置可进入运行记录.

## Architecture Extensions

四个正式入口位于 `agents/{sl,sc,cl,lc}/agent.yaml`.CL/LC 各自加载本目录的 extension,
角色与通信实现不通过共享 policy registry 选择.扩展方法见 [Agent Architectures](../agents/README.md).
Model profile 的 local provider 入口为 `runtime/pi/extensions/local.ts`,相对 container working directory.


## Agent MCP Schema

Agent declaration 使用 `schema_version: 3`.除原有 `id`,`model`,`runtime` 外,必须声明 `mcp`:

```yaml
mcp:
  image: agbench/cl-mcp:dev
  bundle_path: /opt/agbench/mcp
  command: [bin/serve]
  tools: [read, bash, edit, write, grep, find, ls]
```

`image` 是 architecture 自己的 MCP bundle image.`bundle_path` 是 image 内的 absolute source
path;Runner 将提取结果只读挂载到 task 的 `/opt/agbench/mcp`.`command[0]` 相对 bundle root,
必须指向可执行文件;后续 argv 原样传入,不展开 shell 或相对路径.`tools` 是非空,无重复的
ordered exact inventory;adapter 按此顺序向 Agent 注册工具.MCP discovery 顺序不限,
每个 task node 必须返回相同的工具名集合和兼容 Schema.

每个 `agents/<name>/mcp/` 自己维护 server,package 和 Dockerfile.通用构建命令从 Agent YAML
发现 MCP images,不按 SL/SC/CL/LC 名称分支.自定义 package 后更新 workspace lockfile.
MCP 提供 task tools;LC 另声明内部 `publish_help_artifacts`,由 `submit_help` 路由到指定 task node 发布候选文件.
角色 guard 禁止模型直接调用 publisher.CL 的 `execute_local`/`report_stage` 与 LC 的
`consult_cloud`/`submit_help` 由 architecture extension 注册.LC 不设 consultation 次数上限,也不提供次数上限配置.

## Task Schema

Task declaration 使用 `schema_version: 2`,保留 `id`,`instruction`,`environments`,`verifier`.
每个 environment 包含 `description`,`build`,`image`,`network`,`workspace`:

```yaml
schema_version: 2
id: example
instruction: instruction.md
environments:
  workspace:
    description: 包含输入与输出文件的 task environment.
    build:
      context: environment
      dockerfile: Dockerfile.agbench
    image: agbench/example:dev
    network: none
    workspace: /app
verifier:
  node: workspace
```

`workspace` 必须是 task container 内存在且可访问的 absolute POSIX directory,作为 MCP cwd.
Task 不声明通用 `tools` 或 `mcp.command`,也不需要安装 Pi/MCP依赖.旧 task v1/Agent v2
会被 loader 明确拒绝,避免静默使用旧 task-owned server.自定义任务专用 API 仍可属于环境,
当前 schema 不提供额外 task MCP server 合并入口.

本次迁移把开发用 two-node fixture 的专用 Python read 换为 architecture 的原生 Pi read.
Pi 支持 task container 内的绝对路径,workspace 只决定相对路径解析,并非文件访问 sandbox.
Formal task 的 instruction,Verifier,reference 和原始 evidence 保留;部署文件变化及删除的
MCP 源文件 hash 记录于 `tasks/agtasks/aoc-import.json`.
