# AgBench Runner

AgBench Runner 负责执行一次完整的 benchmark attempt.它读取 workload declaration,准备隔离 environment,启动被测 Agent application,收集 Pi RPC events,执行 Verifier,并保存 attempt artifacts.

## Responsibility Boundary

Runner 负责:

- 读取和验证 workload `task.yaml`.
- 为每次 attempt 创建独立 run directory.
- 构建和启动 workload 声明的 Docker containers.
- 为每个 environment node 分配稳定 container identity.
- 启动per-attempt MCP gateway并生成不包含Docker authority的runtime node configuration.
- 创建per-attempt Agent container或在长期Agent service中启动独立Pi worker.
- 应用 Agent declaration 中的 fixed parent model 和 static environment.
- 向Agent container传递MCP extension path,node configuration,parent model selector和声明允许的host environment variables.
- 通过 Pi RPC 发送 workload instruction.
- 保存root Pi RPC和container FD 3经framed stderr转发的subagent raw event streams.
- 提取 Agent final response.
- 执行 workload Verifier.
- 保存 reward 和 attempt metadata.
- 在 attempt 结束后停止由本次 attempt 创建的 containers.
- 在独立experiment window中采样带`agbench.role` label的container resources.
- 每个sampling tick记录host CPU,memory,GPU以及独立container network namespace的I/O.

Runner 不负责:

- 实现 Agent application.
- 决定 Agent 内部的 model,router 或 subagent organization.
- 实现 architecture 提供的 MCP tools.
- 修改 workload ground truth.
- 根据预期答案干预 Agent execution.
- 替代 workload Verifier 判断 correctness.

## Concurrent Experiment

`agbench experiment run`从formal panel生成一次固定seed的全量无放回permutation,并通过固定数量
的independent service workers持续补位.所有task各执行一次;attempt terminal后对应slot立即读取
下一个queue entry.不同Agent organizations复用相同`queue.json`和SHA-256即可形成paired comparison.

```bash
uv run --project runner agbench experiment run \
  --experiment-id msi-sl-c1-v1 \
  --agent agents/sl/agent.yaml \
  --selection benchmarks/panel-60.yaml \
  --output-directory results/msi-sl-c1-v1 \
  --concurrency 1 \
  --seed 42 \
  --timeout 7200 \
  --verifier-timeout 900 \
  --interval-ms 100
```

该command要求匹配的长期Agent service,所需inference service和全部panel workload images已经
ready.它不构建images,但会在创建artifacts和开始计时前检查全部declared images,缺失时一次性列出
并退出.Resource collection window只包含queue execution.核心artifacts为
`queue.json`,`schedule.jsonl`,`runs/`,`resources.jsonl`和包含benchmark
configuration的`experiment.json`.

每组开始执行前自动写入`CONFIGURATION.md`,记录Host name,model,image tag,queue hash,
session concurrency,deadlines和采样间隔;它不保存credentials,也不替代实际image ID或server参数快照.

Experiment attempt ID使用`<experiment-id>-<queue-index>`短格式.Workload identity保存在queue和
schedule artifacts中;短ID保证Host和Agent container内的Unix socket paths不超过Linux
`sockaddr_un`限制.


## Attempt Lifecycle

一次 attempt 按以下顺序执行:

```text
load workload
    ↓
create attempt directory
    ↓
    optionally build environment images
    ↓
prepare architecture MCP bundle
    ↓
start environment containers with read-only MCP mount
    ↓
start Host MCP gateway
    ↓
write runtime/mcp-nodes.json
    ↓
create ephemeral Agent container
or exec worker in Agent service
    ↓
attach Pi RPC transport
    ↓
send instruction through Pi RPC
    ↓
collect events until agent_settled
    ↓
extract final response
    ↓
stop Agent worker
    ↓
stop MCP gateway
    ↓
measure workload persistent state
    ↓
inject private tests into verifier node
    ↓
run /tests/test.sh in the same container
    ↓
download Verifier logs and reward
    ↓
collect bounded Verifier artifacts
    ↓
stop containers
    ↓
write result metadata
```

如果中间阶段失败,Runner 仍然必须保存已经产生的 events 和 failure metadata,然后清理本次 attempt 创建的 containers.

## Key Invariants

Pi readiness与MCP initialization/tool discovery共享120s startup deadline.预算从Host启动
worker前开始,通过read-only runtime `pi-startup.json`传入container;spawn,extension加载和所有
nodes/pages都消耗同一预算,不逐层重置.超时后的process cleanup可额外耗时.该跨process时钟
要求Host与container使用同一Linux kernel的CLOCK_MONOTONIC,不支持独立time namespace.
`startup_timeout_seconds`写入attempt和experiment metadata,绝对deadline记录在spawn event.
Agent prompt deadline和Verifier deadline独立计时;startup设置不改变tool execution timeout.
MCP执行预算和typed content规则见[MCP Adapter](../runtime/pi/mcp-adapter/README.md#key-invariants).
部署此contract时必须同时更新Runner并重建Agent images,随后重新创建长期Agent services;
仅更新Host代码不会改变旧image中的wrapper/extension.

每次 attempt 必须具有唯一的 `attempt_id`.

所有 attempt artifacts 必须保存在:

```text
.agbench/runs/<attempt_id>/
```

Runner 生成的 container 必须带有以下 Docker labels:

```text
agbench.attempt_id
agbench.task_id
agbench.node_id
agbench.role=workload
```

Architecture 声明 exact tool names,task 只声明 environment/workspace.同一 architecture 的
MCP bundle 在每个 environment node 暴露相同 tool names 和 schemas.

例如:

```text
read(node="node_1",path="hello-1.md")
```

`node` 是 Pi adapter 注入的 required reserved argument.`container`和`command`只保存在Host
gateway routes中,不得写入Agent-visible runtime configuration或作为model tool arguments暴露.

Agent container不得挂载Docker socket.Per-attempt gateway capability必须在private Verifier注入前
撤销.

`service` mode中的每个attempt必须启动独立Pi process和RPC stream.Service只共享Agent image,
dependencies,credentials和container cgroup,不得共享Pi session或model context.Service
configuration fingerprint必须匹配Agent declaration以及Agent/MCP两个resolved image IDs.

Root 和 subagent 原始 Pi events 必须按 Runner 接收顺序保存.每个 subagent source 必须通过
`parent_tool_call_id` 关联到 parent tool call.后续 timing 和 metrics 应从原始 events 派生,
不得只保存聚合结果.

Workload `tests/` 只允许在 Agent 结束后复制到 target container 的 `/tests`.Runner 必须先清理
reserved `/tests`,`/logs/agent` 和 `/logs/verifier`,再注入 final response 和 private Verifier.
注入后Runner以root仅调整tests的read/execute permission和Verifier log directories的write
permission;Verifier command仍使用workload container的default user执行.

Verifier failure 不得被转换为成功.Attempt execution failure 和 correctness failure 必须分别记录.

## MCP Deployment

Agent schema v3 的 `mcp` 定义 image,bundle path,相对入口 command 和 exact tools.
Task schema v2 的每个 environment 定义 absolute `workspace`,不再打包通用 MCP server.
Runner 提取 MCP image 内的 bundle,按 immutable image ID 和 source path 缓存;跨进程 lock 与
原子发布防止并发 attempt 使用半成品.缓存只读挂载到 task `/opt/agbench/mcp`,不会计入
task writable layer.默认缓存位于 runs parent 下的 `cache/mcp`;experiment 在采样前预热.

MCP process 继承 task 默认 user,用 task workspace 作为 cwd.只向它注入 workspace/offline
运行配置,不注入 model credentials.Agent service fingerprint包含MCP配置与image ID;修改后
需要重建镜像并重新创建匹配的service.

`mcp-deployment.json` 与 `runner.mcp_bundle_ready` 保存实际 MCP image ID,source bundle path,
command 和 tools.这些 deployment records 不包含 gateway capability.

## Attempt Artifacts

Verifier通过`/logs/artifacts`声明需要保存的最终产物.Runner在cleanup前导出为`artifacts/`,
并写`artifacts-manifest.json`记录phase=`verifier`,size,SHA256和采集状态.
默认上限256MiB、1024 archive entries、30s;拒绝路径逃逸和链接,不导出整个container.
Verifier异常/timeout也尝试采集,诊断失败不改变原reward或异常.该目录不是验证前的Agent快照,
无法恢复Verifier尚未保存的文件;`unavailable/limited/timeout`必须与完整产物区分.

每次 attempt 计划产生:

```text
.agbench/runs/<attempt_id>/
├── attempt.json
├── events.jsonl
├── metrics.json
├── final-response.txt
├── runtime/
│   └── mcp-nodes.json
└── verifier/
    ├── reward.txt
    ├── stdout.log
    └── stderr.log
```

其中:

- `attempt.json`:Attempt identity,lifecycle status,Agent configuration 和 failure information.
- `runtime/mcp-nodes.json`:Pi MCP adapter 使用的 exact tools,public nodes 和已失效的
  per-attempt gateway capability.
- `events.jsonl`:未经重排的 Pi RPC events.
- `metrics.json`:从events自动派生的LLM call,token,cost,tool payload,redundancy,activity和state metrics.
- `final-response.txt`:从最终 Agent response 提取的文本.
- `verifier/reward.txt`:Harbor-compatible Verifier 输出的 reward.
- `verifier/stdout.log`:Verifier stdout.
- `verifier/stderr.log`:Verifier stderr.

## Quick Start

安装 Runner dependencies:

```bash
uv sync --project runner --group dev
```

运行 Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner
```

运行 Pi RPC subprocess integration Tests:

```bash
uv run --project runner pytest \
  tests/integration/runner/pi_rpc
```

运行 shared Verifier Docker integration Test:

```bash
AGBENCH_TEST_VERIFIER_IMAGE=agbench/read-hello:dev \
uv run --project runner pytest \
  tests/integration/runner/verifier/test_shared_verifier.py
```

运行 Host MCP gateway Docker integration Test,覆盖四种 architecture 和双 node:

```bash
pnpm --dir runtime/pi image:build
docker build -t agbench/mcp-test-task:dev tests/integration/runner/mcp_gateway/fixture
AGBENCH_TEST_MCP_GATEWAY_IMAGE=agbench/mcp-test-task:dev \
uv run --project runner pytest tests/integration/runner/mcp_gateway
```

运行一次 `read-hello` workload:

```bash
uv run --project runner agbench run \
  tasks/tests/read-hello/task.yaml \
  --agent agents/sc/agent.yaml \
  --build
```

管理长期Agent service并运行warm attempt:

```bash
uv run --project runner agbench agent-service start \
  --agent agents/sl/agent.yaml

uv run --project runner agbench run \
  tasks/tests/read-hello/task.yaml \
  --agent agents/sl/agent.yaml \
  --agent-mode service

uv run --project runner agbench agent-service stop \
  --agent agents/sl/agent.yaml
```

`--build` 仅构建 workload environment images.Agent/MCP images 预先由
`pnpm --dir runtime/pi image:build` 构建.后续 attempts 可以省略该 option.
Agent prompt 默认 hard timeout 为 3600 seconds.可以通过 `--timeout <seconds>` 为单次 attempt 覆盖.
需要观察 Agent 自然结束时可以使用 `--no-timeout`;该 option 只移除 Agent prompt deadline,
不会移除 Verifier timeout 或外部 process/container controls.

在并发attempts外围运行experiment-level resource collector:

```bash
uv run --project runner agbench resources collect \
  --experiment-id qwen-concurrency-01 \
  --interval-ms 100
```

Collector以前台process运行.按`Ctrl-C`或发送`SIGTERM`后,它会完成
`.agbench/experiments/<experiment-id>/resources.jsonl`和原始记录.详细measurement boundary和metric semantics见
[`src/agbench_runner/resources/README.md`](src/agbench_runner/resources/README.md).

运行一次 Cloud-Local smoke attempt:

```bash
uv run --project runner agbench run \
  tasks/tests/read-hello-two-node/task.yaml \
  --agent agents/cl/agent.yaml \
  --build
```

临时检查一个 attempt 的 derived metrics:

```bash
uv run --project runner python -m agbench_runner.metrics \
  .agbench/runs/<attempt_id>
```

Runner会为每次attempt自动生成`schema_version: 1`的`metrics.json`.该命令用于从
`events.jsonl`临时重算并输出到stdout.

## Public Entry Points

- `agbench_runner.cli:main`:Runner CLI entry point.
- `agbench_runner.agent`:Agent declaration loading 和 Runner-controlled Pi RPC command construction.
- `agbench_runner.agent_container`:Agent container create,attach identity 和 cleanup lifecycle.
- `agbench_runner.agent_service`:长期Agent service identity,fingerprint,lifecycle和worker exec command.
- `agbench_runner.workload`:Workload declaration loading 和 validation.
- `agbench_runner.attempt`:Single-attempt orchestration.
- `agbench_runner.docker`:Docker image,container lifecycle,container command 和 artifact transfer.
- `agbench_runner.events`:Observation timestamp,identity,sequence 和 JSONL artifact writing.
- `agbench_runner.metrics`:从`events.jsonl`计算per-call serving,token,USD cost,tool payload,redundancy和activity metrics.
- `agbench_runner.mcp_bundle.prepare_mcp_bundle`:缓存并验证 architecture MCP bundle,供 task node 只读挂载.
- `agbench_runner.mcp_gateway`:Host-owned node routing,capability validation和MCP stdio forwarding.
- `agbench_runner.pi_rpc`:Pi RPC process,root JSONL transport和Host/container subagent event collection.
- `agbench_runner.runtime_config`:Agent-visible authority-free MCP configuration generation.
- `agbench_runner.verifier`:Harbor-compatible shared-container Verifier execution.
- `agbench_runner.artifacts.collect_verifier_artifacts`:有界导出Verifier声明产物及hash manifest.

## Dependency Constraints

Runner runtime 优先使用 Python standard library.

允许的直接 runtime dependency:

- `PyYAML`:解析 workload YAML.

Docker integration 使用 Docker CLI,暂不依赖 Docker Python SDK.

Pi integration使用JSONL over stdin/stdout.Agent container wrapper在container内部为Pi保留FD 3,
再以framed stderr向Runner转发subagent events,不依赖Pi internal TypeScript API.

## Related Design

- `MEASUREMENT.md`:Observation envelope,clock semantics,lifecycle boundary 和 V1 metrics definitions.

## Project Location

CLI 使用 cwd 向上查找 `agbench.toml`,也可传 `--project-root PATH`.Python package 可以安装在项目外,
MCP extension 和 task assets 由 project root 定位.公开 CLI 不包含 report command.

Agent declaration 的 model/static environment 支持显式环境模板,语法和配置优先级见
[Compatibility Declarations](../docs/CONFIGURATION.md#compatibility-declarations).

## Model And Serving Entry Points

- `agbench_runner.models.load_profile`:读取并验证项目选择的 model profile.
- `agbench_runner.models.resolve_agent_models`:将组织 local/cloud 引用解析为执行配置.
- `agbench_runner.models.serving_environment`:将同一 profile 转换为 serving model 参数.
- `agbench_runner.serving.manage_serving`:结合设备 env 执行 Compose config/up/down.

Schema 和直接可执行命令见 [Configuration](../docs/CONFIGURATION.md).该层不安装驱动或下载模型,
组织 declarations 不依赖 provider adapter 的内部环境字段.

## Device And Panel Entry Points

- `agbench_runner.device.load_device`:读取并校验设备文件,相对路径以 project root 为基准.
- `agbench_runner.device.device_environment`:单次 CLI 内应用设备值,结束后恢复 Host environment.
- `agbench_runner.panel.build_panel`:先验证整个 panel,再构建去重的 task images;dry-run 不调用 Docker.

所有 CLI subcommands 支持 `--device-env PATH`,无需重复使用 `uv --env-file device.env`.
参数语法,优先级与构建示例见 [Configuration](../docs/CONFIGURATION.md) 和 [Panels](../benchmarks/README.md).

### Persistent Child Measurement

持续 child 的阶段事件保持相同 agent identity,各阶段关联自己的 parent tool call.
执行时间按各 active stage 求和;压缩 usage 独立记录并计入 totals,详见 [Artifacts](../docs/ARTIFACTS.md).
同一 attempt 内复用 session 不改变 Runner 的跨 task concurrency 或 task container isolation.
