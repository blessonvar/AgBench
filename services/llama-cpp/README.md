# Local Inference Service

CUDA and Vulkan share the model profile and `launch.sh`; backend builds and device parameters differ.
Weights are mounted read-only. The `agbench.role=llm-service` label enables Runner discovery.

## Host GPU Setup

Install Docker Engine and Compose, and verify `docker info` works for the user running AgBench.
Host drivers must support the actual GPU. AgBench does not install kernel drivers, configure the
host GPU runtime, or change device permissions.

### NVIDIA / CUDA

Install a compatible NVIDIA driver and the
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
Follow its Docker runtime configuration steps. Schedule any required Docker daemon restart around
existing containers. The supplied image builds with CUDA 12.8.1; a compatible host driver is required,
but a host CUDA SDK or `nvcc` installation is not.

```bash
nvidia-smi
docker run --rm --gpus all ubuntu nvidia-smi
```

Both commands should recognize the intended GPU. Set `CUDA_DOCKER_ARCH` in `device.env` for that GPU;
the default `120` is not universal. See [Docker GPU access](https://docs.docker.com/engine/containers/gpu/).

### AMD / Vulkan

Use a Linux kernel, amdgpu driver, and firmware supporting the GPU. The image installs the Vulkan
loader and Mesa user-space driver; this backend does not require a full host ROCm SDK.
[Mesa RADV](https://docs.mesa3d.org/drivers/radv.html) explains the user-space/kernel-driver boundary.

```bash
ls -l /dev/dri/renderD* /dev/kfd
```

Select the correct render node with `LLAMA_RENDER_DEVICE` and ensure Docker can access it.
The current Compose file also maps `/dev/kfd`, so that node must exist for this template to start;
this is a template requirement, not a universal Vulkan requirement. Host `vulkaninfo` is an optional
diagnostic requiring host Vulkan packages; the supplied container has its own user-space libraries.

## Quick Start

```bash
umask 0002
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
# Edit model storage, GPU target/device, and KV capacity for your hardware.
uv run models/download.py --dry-run
uv run models/download.py
uv run --project runner agbench serving config --backend cuda
uv run --project runner agbench serving up --backend cuda
curl --fail http://127.0.0.1:8080/health
```

Wait for `/health` to succeed before starting tasks; model loading may take time.
Use `--backend vulkan` for AMD; do not start both on the same endpoint. Both default to 8 slots.
The shared KV pool defaults to 65536 tokens for CUDA and 524288 for Vulkan. Explicit
`LLAMA_CTX_SIZE`/`LLAMA_PARALLEL` override these defaults. `--device-env PATH` chooses device settings;
`agbench.toml` chooses the model profile. Direct Compose invocation does not resolve YAML profiles.

## Public Entry Points

- `compose.cuda.yaml` / `compose.vulkan.yaml`: pinned llama.cpp source builds and GPU access.
- `launch.sh`: resolved configuration to llama-server arguments, including optional MTP.
- `device.env.example`: device settings without model definitions.
- `agbench_runner.serving.manage_serving`: resolve configuration and invoke Compose.

The host needs drivers, Docker, and GPU access; NVIDIA additionally needs Container Toolkit.
The build fetches the pinned Git revision without a local llama.cpp checkout. Use the standalone
[model downloader](../../models/README.md#download-local-models) to prepare weights. Main/draft paths
resolve under `LLAMA_MODEL_ROOT`.

## Lifecycle

`serving config` inspects configuration, `up` builds and starts, and `down` stops/removes the service.
Agent services are independent. Recreate services after profile or device changes. Shared KV capacity
and Agent context differ; see [Configuration](../../docs/CONFIGURATION.md). Base images and system
package patches are not fully pinned; retain actual image digests and model hashes for reproduction.
