# pytorch-model-cli Verifier Tests

本 directory 保留 pinned Terminal-Bench 2 Verifier semantics.这些文件仅在 Agent execution 结束后由 Runner 注入 target container.

## Files

- `test.sh`:先执行 asset preflight,成功后才进入原 pytest/reward protocol;预检失败退出且不写 reward.
- `test.upstream.sh`:Byte-preserved official dependency bootstrap 和 pytest invocation.
- `test_outputs.py`:保持原 reward assertions,50 个 expected predictions 和 DataLoader,仅改用私有 cache.
- `upstream_test_outputs.py`:修改前的完整 assertions,用于 AST equivalence 和 provenance 检查.
- `mnist_assets.py`:STDLib-only hash/size/IDX preflight,没有网络恢复或评分职责.
- `private_mnist.py`:test-only MNIST subclass,沿用原 loader/transform/样本顺序并强制 `download=False`.
- `assets/`:两份原 test IDX 和 source/hash manifest,只在 Agent 结束后注入,不进入 image.

## Quick Start

在 workload container 中晚注入 `/tests` 后执行 `bash /tests/test.sh`.
Host 可执行 `python3 workloads/terminal-bench-2/pytorch-model-cli/tests/mnist_assets.py` 检查缓存.
无需 runtime 下载;缺/坏 cache 在 pytest 前报 infrastructure error,不能等同 task reward=0.
