# Private MNIST Test Assets

此处仅缓存 MNIST test split 的原始 images/labels,共 7,850,024 bytes.文件名,原 gzip source URL,
官方 MD5,gzip SHA256/size 和解压后 SHA256/size 均固定在 `manifest.json`.
来源定义为 torchvision v0.22.1;没有 train split,没有新增或改动样本及 expected predictions.

Runner 在 Agent execution 结束后随 `/tests` 注入这些 files.它们不进入 workload image,
不依赖 Agent 可修改的 `/app/data`.原 image 内 `/app/data` 和其他 Agent 输入保持不变.

## Quick Start

从 repo root 执行:

```bash
python3 workloads/terminal-bench-2/pytorch-model-cli/tests/mnist_assets.py
```

`mnist_assets.py` 只检查私有 files,没有 runtime fetch fallback.缺失、非 regular file,
错误 size/hash/IDX header 会直接失败.准备记录在 `results/verifier-assets-20260909/`,
不是运行依赖;原始 gzip 在本机 `/tmp/effbench-mnist-test-assets-dASYxI/`.
