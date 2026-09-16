# AgBench

AgBench 在隔离 Docker task environments 中比较 Agent organizations 的 correctness 和执行行为.
Runner 执行任务,调用任务自带 Verifier,保存 reward,events,tokens,timing 和原始资源采样.

## Repository Map

| Directory | Responsibility |
| --- | --- |
| `runner/` | Python CLI,attempt lifecycle,并发调度和原始测量 |
| `agents/` | 四种独立 Agent architectures,MCP tools,协作实现和 prompts |
| `runtime/pi/` | 共享 Pi dependency,provider 和 process transport |
| `tasks/` | task declarations,instructions,environment images 和 Verifiers |
| `models/` | local/cloud model profiles,由 `agbench.toml` 统一选择 |
| `benchmarks/` | 正式 panel manifest |
| `runtime/pi/mcp-adapter/` | Pi 到 Host MCP gateway 的 tool adapter |
| `services/llama-cpp/` | CUDA 和 Vulkan 模型服务构建配置 |
| `tests/` | Unit,Contract 和真实边界 Integration Tests |
| `docs/` | 配置和 artifact contract |
| `legacy/` | 本地旧架构与控制配置归档,不参与正式执行或构建 |

`research/`,`analysis/`,`results/`,`.agbench/` 和 `.data/` 不纳入 Git.研究过程,跨实验汇总与绘图不属于公开 runtime.

## Requirements

使用 Linux,Docker Engine,支持 Git build context 和 `dockerfile_inline` 的 Docker Compose,
Python 3.14+,uv,Node.js 24 和 pnpm 12.0.0.本地推理另需匹配的 GPU driver 和 GGUF 模型;
云端调用需自行提供 provider credential.首次安装和 image build 需要网络.

## Quick Start

先准备 Node.js 和 pnpm,然后从 clone 的项目根目录安装依赖并构建 Agent 与各 architecture MCP images:

```bash
npm install --global pnpm@12.0.0
```

Docker 构建会按对应 `package.json` 的 `packageManager` 字段安装 pnpm.

```bash
pnpm install --frozen-lockfile
uv sync --project runner --group dev
pnpm --dir runtime/pi image:build
cp .env.example .env
# 在 .env 中填写 DEEPSEEK_API_KEY.
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml \
  --agent agents/sc/agent.yaml --build
```

默认输出为 `.agbench/runs/<attempt-id>/`.命令需从项目目录执行,或在 CLI subcommand 前传入
`--project-root /path/to/AgBench`.显式传入的 Agent/task 路径相对 cwd;panel 内 task paths 相对 panel 文件.
项目定位依据 `agbench.toml`,不依赖 Python package 安装位置.

## Local Setup And Full Panel

Local 实验先准备设备文件,示例中 `LLAMA_MODEL_ROOT=.data/models` 指定项目内的模型目录,可自行修改.所有 AgBench CLI 入口自动加载该文件:

```bash
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
uv run models/download.py
uv run --project runner agbench serving up --backend cuda
```

AMD 换成 `--backend vulkan`.服务健康后先运行 smoke;完整 panel 的 task images 可独立构建:

```bash
uv run --project runner agbench panel build --dry-run
uv run --project runner agbench panel build
```

`panel build` 不调用模型、不运行 Verifier.之后启动所选 Agent service 再执行 experiment,
完整命令见 [Configuration](docs/CONFIGURATION.md#quick-start).

## Agent Organizations

[Agent Catalog](agents/README.md) 提供 Single-Local,Single-Cloud,Cloud-Local 和 Local-Cloud
的 YAML 入口.四种组织的角色与工具边界见 [Organizations](docs/AGENT-ORGANIZATIONS.md).
本地服务见 [llama.cpp](services/llama-cpp/README.md),并发实验见 [Runner](runner/README.md).

## Validation

```bash
uv run --project runner pytest tests/unit/agbench/runner tests/contract/agents
node --experimental-strip-types --test \
  tests/unit/agbench/agents/*/*.test.mts tests/unit/agbench/runtime/pi/*.test.mts
```

Integration Tests 所需 Docker images 和环境变量见对应 test directory README.
公开 artifact contract 见 [Artifacts](docs/ARTIFACTS.md).导入 task 的原始许可和 provenance 随 task 保留.

模型与设备分层配置见 [Configuration](docs/CONFIGURATION.md),模型服务由 `agbench serving` 显式管理.
