# Local Inference Service

CUDA 和 Vulkan 使用同一个 model profile 与 `launch.sh`,只有 backend build 和设备参数不同.
模型只读挂载,服务使用 `agbench.role=llm-service` label 供 Runner 发现.

## Quick Start

```bash
cp services/llama-cpp/device.env.example services/llama-cpp/device.env
# 示例设置 LLAMA_MODEL_ROOT=.data/models;可修改为其他相对或绝对路径.
uv run --project runner agbench serving config --backend cuda
uv run --project runner agbench serving up --backend cuda
curl --fail http://127.0.0.1:8080/health
```

Vulkan 替换 `--backend cuda` 为 `--backend vulkan`.两个服务不同时启动.默认均为 8 slots;shared KV pool 默认 CUDA=65536,Vulkan=524288 tokens.
设备文件中的显式 `LLAMA_CTX_SIZE` 或 `LLAMA_PARALLEL` 覆盖对应默认值.
`--device-env PATH` 选择设备文件,模型由 `agbench.toml` 的 model_profile 统一选择.
直接调用 Compose 不会读取 YAML profile,通常应使用上述 CLI.

## Public Entry Points

- `compose.cuda.yaml`:固定 llama.cpp revision 的 CUDA build 和 GPU access.
- `compose.vulkan.yaml`:同一 revision 的 Vulkan build 和 GPU access.
- `launch.sh`:将解析后的模型与设备配置转换为 llama-server argv,可选 MTP.
- `device.env.example`:设备参数模板,不包含模型信息.
- `agbench_runner.serving.manage_serving`:profile 与设备文件解析后调用 Compose.

Host 必须准备驱动,Docker 和可访问的 GPU.NVIDIA 另需 Container Toolkit.
源码从固定 Git revision 获取,无需本地 checkout;模型权重可用独立 [download.py](../../models/README.md#download-local-models) 脚本准备.
Profile 中 model_file/draft_file 相对 LLAMA_MODEL_ROOT 解析,实际输入以 [Model Profiles](../../models/README.md) 为准.

## Lifecycle

`agbench serving config` 只检查配置,`up` 构建并启动,`down` 停止并移除.
Agent service 独立管理.修改 profile/device file 后应重新创建相应服务.
共享容量和 Agent context 的区别见 [Configuration](../../docs/CONFIGURATION.md).
基础 image 和系统 package 未锁定 patch;精确复现需保存实际 image digest 和模型 hashes.
