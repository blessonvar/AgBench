# AgBench

AgBench is a benchmark for evaluating agent systems across configurable devices, deployment
architectures, and workload concurrency levels. It provides 60 tasks from GAIA, TUA-Bench, and
Terminal-Bench 2, with isolated Docker environments, task-specific verifiers, and measurements of
task outcomes, model usage, execution time, and system resources. Users can run the provided agent
architectures or integrate their own.

## Benchmark Overview

![AgBench workflow: 60 tasks across eight categories, device and architecture configurations, isolated agent execution on shared resources, and measurement of success, performance, cloud API cost, and data exposure.](docs/assets/benchmark-overview.png)

AgBench evaluates tasks under controlled combinations of devices, deployment architectures, and
workload concurrency levels. Tasks execute in isolated environments while sharing device resources.
Task-specific verifiers and execution traces support analysis of task success, end-to-end performance,
cloud API cost, and data sent to cloud models.

The repository includes four agent architectures as starting points for evaluation and customization.

| Architecture | Dir | Execution |
| --- | --- | --- |
| LO: Local-Only  | `agent\sl` | One Agent using a local model |
| CO: Cloud-Only  | `agent\sc` | One Agent using a cloud model |
| HCL: Hybrid Cloud-Led  | `agent\cl` | Cloud Planner coordinating a persistent Local Executor |
| HLL: Hybrid Local-Led | `agent\lc` | Local Agent with on-demand Cloud assistance and review |

Start with the cloud-only smoke task below; it needs no local inference GPU. See
[Agents](agents/README.md) for policies and custom architectures.

## AgBench Execution Trace Dataset

The execution trace dataset accompanying the AgBench paper is hosted on Zenodo.
Access it through the [anonymous sharing link](https://zenodo.org/records/22965304?preview=1&token=eyJhbGciOiJIUzUxMiJ9.eyJpZCI6IjkzMzc2ZWNkLTAxOTAtNDMwZC1iZjY3LWVmNzljYThmYzdhMiIsImRhdGEiOnt9LCJyYW5kb20iOiJlOThmMzk4NGRlZTU4YzFiYmVhMThmYWE4ZTk0MGIzNyJ9.Cahp_bNMFDqW-l64BXYYNLM0M0e8iAgjyjO8PxVZsAKZEHZBtku3TSr_ls9yuOCyZ8BEKotlwcgd1NAXNH3VOA).

## Requirements

Use Linux, Docker Engine with Compose, Python 3.14+, uv, Node.js 24, and pnpm 12.0.0.
Compose must support the supplied GPU settings, Git build contexts, and `dockerfile_inline`.
The current user must be able to run Docker. Installation, image builds, and model downloads need
network access. Cloud examples call a real provider using your credentials.

```bash
docker info
docker compose version
uv --version
node --version
```

Local inference additionally requires host GPU setup. AgBench does not install host drivers:

| Backend | Prepare on the host | Provided by the image build |
| --- | --- | --- |
| NVIDIA / CUDA | Compatible NVIDIA driver, NVIDIA Container Toolkit, Docker GPU runtime configuration | CUDA build dependencies and llama.cpp |
| AMD / Vulkan | Supported kernel, amdgpu driver/firmware, accessible GPU device nodes | Vulkan loader, Mesa drivers, build dependencies, llama.cpp |

Host `nvcc` is not required for these Docker builds; the Vulkan route does not require a full ROCm SDK.
Follow [GPU Setup](services/llama-cpp/README.md#host-gpu-setup) before starting local inference.

## Quick Start

Open a shell in the cloned repository root. Use `umask 0002` in setup and experiment launch scripts
so public MCP bundles are readable across task UIDs. Keep credentials private.

Install dependencies and build the shared Agent image plus all four MCP images:

```bash
umask 0002
npm install --global pnpm@12.0.0
pnpm install --frozen-lockfile
uv sync --project runner --group dev
pnpm --dir runtime/pi image:build
cp .env.example .env
chmod 600 .env
```

Edit `.env` and fill in `DEEPSEEK_API_KEY`. The supplied profile uses DeepSeek V4 Flash with high
thinking. Do not overwrite an existing `.env` when revisiting setup. Run a cloud-only smoke task:

```bash
uv run --env-file .env --project runner agbench run \
  tasks/tests/read-hello/task.yaml --agent agents/sc/agent.yaml \
  --attempt-id smoke-sc-01 --build
```

`--build` builds the task environment; Agent/MCP images were built separately above.
Use a new attempt ID when repeating a run. Inspect the result:

```bash
cat .agbench/runs/smoke-sc-01/attempt.json
cat .agbench/runs/smoke-sc-01/verifier/reward.txt
cat .agbench/runs/smoke-sc-01/final-response.txt
```

A successful smoke task has status `completed` and reward `1`. `completed` alone does not guarantee a
correct answer. `metrics.json` contains per-attempt metrics; `events.jsonl` contains the Agent trace.
Host/container resource sampling is managed by `experiment run`, not a standalone `run`.
See [Troubleshooting](#troubleshooting) if the task fails.

## Local Inference

Complete the common setup above and [host GPU setup](services/llama-cpp/README.md#host-gpu-setup).
SC does not need these steps; SL, CL, and LC do.

```bash
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
```

Review configuration **before downloading or building**:

| Setting | Where | Supplied configuration |
| --- | --- | --- |
| Models and compatibility | Profile selected by `agbench.toml` | Qwen3.8 27B Q6 with MTP draft; DeepSeek V4 Flash |
| Model storage | `device.env`: `LLAMA_MODEL_ROOT` | `.data/models`, relative to this project |
| CUDA compilation target | `device.env`: `CUDA_DOCKER_ARCH` | `120`; change for the actual NVIDIA GPU |
| AMD render device | `device.env`: `LLAMA_RENDER_DEVICE` | `/dev/dri/renderD128`; verify the actual device |
| Shared KV pool | `device.env`: `LLAMA_CTX_SIZE` | CUDA 65536; Vulkan 524288 tokens |
| Serving slots | `device.env`: `LLAMA_PARALLEL` | 8; independent of experiment concurrency |

These defaults target the original experiment hardware, not every GPU. Choose a model and KV capacity
that fit your device; the Vulkan pool can consume substantial memory. Profiles specify per-Agent
context/output limits separately from the serving pool. See [Models](models/README.md) and
[Configuration](docs/CONFIGURATION.md) to customize these settings.

Download models, inspect serving configuration, and start **one** backend:

```bash
uv run models/download.py --dry-run
uv run models/download.py
uv run --project runner agbench serving config --backend cuda
uv run --project runner agbench serving up --backend cuda
curl --fail http://127.0.0.1:8080/health
```

For AMD, replace `cuda` with `vulkan` in both serving commands. Adjust the health-check port if you
changed `LLAMA_PORT`. Model loading can take time; continue only when `/health` succeeds. Both backends
build pinned llama.cpp source in Docker; no precompiled local llama.cpp checkout is needed.

```bash
uv run --project runner agbench run tasks/tests/read-hello/task.yaml \
  --agent agents/sl/agent.yaml --attempt-id smoke-sl-01 --build
```

Check the result as above, using `smoke-sl-01`. For an existing compatible external inference service,
set `LOCAL_LLM_BASE_URL` in the device file and skip local model download/deployment.

## Run The Full Panel

Build all 60 task images first. The dry run only lists builds; the next command performs them:

```bash
uv run --project runner agbench panel build --dry-run
uv run --project runner agbench panel build
```

Choose an architecture and start its Agent service. This example runs SC; substitute `sl`, `cl`, or
`lc` after the required local inference setup. Keep the same architecture for start, run, and stop:

```bash
uv run --env-file .env --project runner agbench agent-service start --agent agents/sc/agent.yaml
uv run --env-file .env --project runner agbench experiment run \
  --experiment-id sc-c1-01 --agent agents/sc/agent.yaml \
  --selection benchmarks/panel-60.yaml --output-directory results/sc-c1-01 \
  --concurrency 1 --seed 42 --timeout 7200 --verifier-timeout 900 --interval-ms 100
uv run --env-file .env --project runner agbench agent-service stop --agent agents/sc/agent.yaml
```

Use new experiment IDs/output directories for subsequent runs. Set `--concurrency` to 1, 2, 4, or 8
for the intended matrix; reuse the seed for paired task order. Service startup and image builds occur
before measurement. `experiment run` does not build missing images or start the Agent service.

Results are under `results/sc-c1-01/`: `schedule.jsonl` records outcomes, `queue.json` records order,
`resources.jsonl` records resource samples, and `CONFIGURATION.md` records run settings. Individual
attempt artifacts are under `runs/`. See [Artifacts](docs/ARTIFACTS.md) for reward and metric semantics.
Stop local inference when finished, using the backend you started:

```bash
uv run --project runner agbench serving down --backend cuda
```

## Troubleshooting

| Symptom | First check |
| --- | --- |
| Docker access or GPU startup fails | Run the checks in [GPU Setup](services/llama-cpp/README.md#host-gpu-setup). |
| Authentication fails | Fill in `.env`; use `--env-file .env` for cloud service startup and execution. |
| Local connection fails | Check `/health`, endpoint/port, and `docker logs agbench-llm`. |
| Local model runs out of memory | Review model size, shared KV capacity, and simultaneous requests. |
| MCP permission denied | Check the public bundle permissions below. |
| Attempt fails or receives reward 0 | Read `attempt.json`, `events.jsonl`, and files under `verifier/`; inspect status and reward. |
| Service no longer matches configuration | Stop and recreate it after profile, declaration, or image changes. |

### File Permissions

The Runner extracts public tools into `<output>/cache/mcp/<hash>/files` and mounts them read-only in
task containers. Different task UIDs need read/execute access. Start with `umask 0002`; changing it
later does not repair existing cache roots. For an affected public bundle only:

```bash
ls -ld /path/to/experiment/cache/mcp/*/files
chmod 775 "/path/to/experiment/cache/mcp/<hash>/files"
```

Do not recursively open experiment logs, credentials, or connection configuration. Keep `.env` private.

## Repository Map

| Directory | Responsibility |
| --- | --- |
| `runner/` | CLI, scheduling, task lifecycle, and measurement |
| `agents/` | Four independent architectures, prompts, and MCP tools |
| `runtime/pi/` | Shared Pi dependencies, providers, and process transport |
| `tasks/agtasks/` | 60 formal tasks, data, verifiers, sources, and release hashes |
| `tasks/tests/` | Development and smoke tasks |
| `models/` | Model profiles and standalone downloader |
| `services/llama-cpp/` | CUDA/Vulkan serving templates |
| `benchmarks/` | Formal panel manifest |
| `tests/`, `docs/` | Software tests and configuration/artifact contracts |

Run commands from the project root. For another working directory, pass `--project-root /path/to/AgBench`
before the subcommand. Explicit Agent/task paths remain relative to the working directory; panel paths
are relative to the panel file. See [Runner](runner/README.md) for more CLI details.

## Validation And Release Scope

```bash
uv run --project runner pytest tests/unit/agbench/runner tests/contract/agents tests/contract/tasks
node --experimental-strip-types --test \
  tests/unit/agbench/agents/*/*.test.mts tests/unit/agbench/runtime/pi/*.test.mts
```

[Validation](docs/VALIDATION.md) lists prerequisites, coverage, and remaining limitations. Passing software tests does not establish full image/model acceptance on a new machine.
[Release Boundary](docs/RELEASE-BOUNDARY.md) lists excluded artifacts and remaining release decisions.

## License

AgBench's original code and documentation are licensed under the [MIT License](LICENSE).
Imported benchmark tasks, datasets, assets, and third-party code retain their respective licenses
and are not relicensed by AgBench. See [Task Sources](tasks/agtasks/SOURCES.md) and the notices
included with each task or asset. In particular, the retained
[TUA-Bench license](tasks/agtasks/LICENSE.tua-bench) is CC BY-NC 4.0 and restricts commercial use
of the material it covers.
