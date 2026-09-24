# Configuration

## Three Layers

| Layer | Entry | Responsibility |
| --- | --- | --- |
| Model profile | `agbench.toml` -> `models/*.yaml` | Local/cloud models, context, reasoning, compatibility, GGUF files |
| Device environment | `services/llama-cpp/device.env` | Model root, KV pool, slots, GPU, endpoint |
| Agent declaration | `agents/*/agent.yaml` | Role references, organization, runtime, MCP bundle |

Formal organizations reference roles without duplicating model aliases, compatibility, or thinking.
The loader resolves selectors/adapter settings consistently for parent and child. Resolved model and
static metadata enter the service fingerprint; recreate matching services after profile changes.

## Quick Start

Complete the root [Quick Start](../README.md#quick-start) for dependencies and Agent/MCP images.
For local inference, complete [Host GPU Setup](../services/llama-cpp/README.md#host-gpu-setup) first.
Start setup and experiments with `umask 0002`, including automated launch scripts. The Runner's
public MCP cache must be readable across task UIDs. Changing umask does not repair existing `700`
caches; see [File Permissions](../README.md#file-permissions). Do not relax credential/log permissions.

```bash
umask 0002
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
# Edit GPU target/device and KV capacity for this machine before continuing.
uv run models/download.py
uv run --project runner agbench serving config --backend cuda
uv run --project runner agbench serving up --backend cuda
curl --fail http://127.0.0.1:8080/health
# Continue only after the health check succeeds.
pnpm --dir runtime/pi image:build
uv run --project runner agbench run tasks/tests/read-hello/task.yaml \
  --agent agents/sl/agent.yaml --build
```

The example explicitly sets `LLAMA_MODEL_ROOT=.data/models`. Use `--backend vulkan` for AMD.
These commands do not install host drivers. Wait for service health before tasks. For external
serving, skip deployment and set `LOCAL_LLM_BASE_URL` in the device file.

```bash
uv run --project runner agbench panel build --dry-run
uv run --project runner agbench panel build
uv run --project runner agbench agent-service start --agent agents/sl/agent.yaml
uv run --project runner agbench experiment run \
  --experiment-id single-local-c1 --agent agents/sl/agent.yaml \
  --output-directory results/single-local-c1 --concurrency 1 --seed 42 --timeout 7200
```

`panel build` defaults to `benchmarks/panel-60.yaml`. It validates declarations and conflicting image
inputs, builds sequentially using Docker cache, and stops on failure; it does not call Agents or
verifiers. Use `--selection PATH` for another panel and `experiment run --concurrency` for scheduling.

## Device Loading

All CLI subcommands share the same parser and default file. `--device-env PATH` works before or after
the subcommand; paths resolve from the project root. Selected file values override code defaults and
same-name Host device variables. Missing endpoints derive from `LLAMA_PORT` as
`http://127.0.0.1:<port>/v1`. A missing default file is permitted for cloud-only operations, resource
queries, and panel builds; Local Agents/services require it. An explicitly missing file always fails.
Cloud credentials remain Host environment variables or `uv run --env-file .env` inputs, not device
settings. The standalone downloader shares the parser. Recreate serving and Agent services after changes.

## Device Variables

- `LLAMA_MODEL_ROOT`: explicit relative-to-project or absolute model root, mounted read-only at `/models`; no code fallback.
- `LLAMA_CTX_SIZE`: shared KV capacity, default CUDA 65536 or Vulkan 524288; independent of per-Agent context.
- `LLAMA_PARALLEL`: slots, default 8 for both backends.
- `LLAMA_CACHE_TYPE_K`, `LLAMA_CACHE_TYPE_V`: KV precision, default `q8_0`.
- `LLAMA_BATCH_SIZE`, `LLAMA_UBATCH_SIZE`, `LLAMA_GPU_LAYERS`, `LLAMA_FLASH_ATTN`, `LLAMA_FIT`: serving execution settings.
- `LLAMA_PORT`, `LOCAL_LLM_BASE_URL`: host port and optional explicit Agent endpoint.
- `CUDA_DOCKER_ARCH`, `LLAMA_RENDER_DEVICE`: platform build/device settings.

The file accepts one `NAME=value` per line, comments, and blank lines. Quote values containing spaces.
No shell expansion occurs; duplicate or unsupported keys fail. Models belong in profiles, credentials
in neither file. Nonsecret profile/device settings may enter run records. Profile-derived serving
parameters override old Host model variables.

## Architecture Extensions

The four entry points are `agents/{sl,sc,cl,lc}/agent.yaml`. CL/LC load their own extensions, not a shared
policy registry. The local provider is `runtime/pi/extensions/local.ts`, relative to container cwd.
See [Agent Architectures](../agents/README.md) for extension creation.

## Agent MCP Schema

Agent schema version 3 requires `id`, `model`, `runtime`, and `mcp`:

```yaml
mcp:
  image: agbench/cl-mcp:dev
  bundle_path: /opt/agbench/mcp
  command: [bin/serve]
  tools: [read, bash, edit, write, grep, find, ls]
```

The architecture owns its image and absolute source bundle path. The Runner extracts and mounts it
read-only at task `/opt/agbench/mcp`. `command[0]` is an executable path relative to bundle root;
remaining arguments are passed literally. `tools` is a nonempty, unique, ordered exact inventory.
Discovery order may differ, but every node must expose the same names and compatible schemas.
Build discovery uses declarations, not architecture-name branches. Update the lockfile after package changes.

MCP supplies task tools; LC also declares internal `publish_help_artifacts`, guarded from direct model
access. Extensions register CL `execute_local/report_stage` and LC `consult_cloud/submit_help` plus
Local check tools. LC has no consultation-count limit or configuration for one.

## Task Schema

Task schema version 2 retains `id`, `instruction`, `environments`, and `verifier`:

```yaml
schema_version: 2
id: example
instruction: instruction.md
environments:
  workspace:
    description: Task environment containing inputs and outputs.
    build:
      context: environment
      dockerfile: Dockerfile.agbench
    image: agbench/example:dev
    network: none
    workspace: /app
verifier:
  node: workspace
```

The workspace is an existing, accessible absolute POSIX directory in the task container. It sets cwd,
not a filesystem sandbox. Tasks do not declare generic tools or MCP commands and need no Pi/MCP
installation. Old task v1/Agent v2 declarations fail explicitly. Task-specific APIs may remain environment
services, but the schema has no additional task MCP-server merge mechanism. Task instructions,
verifiers, and references are distributed with source metadata. Current task file hashes are recorded
in `tasks/agtasks/release-manifest.json`; historical development logs are excluded.
