# Terminal-Bench Verifier Asset Tests

`test_mnist_assets.py` 验证两份官方 test IDX 的来源/hash,缺失,损坏,symlink 和 malformed
manifest 的 fail-closed boundary,以及 test-only loader 不启用 download 或 train split.
AST 检查只允许 original assertions 中的 dataset cache/import 变化,不允许改 predictions/threshold.
真实 shell wrapper 测试确认坏 assets 在 pytest 前失败,不会留下 stale reward 或伪造 reward=0.
Ready evidence 检查固定 image,完整 source hashes,三个离线正例和三个独立 controls,
拒绝未对应当前代码的 ready declaration.
这些是 Unit Tests,不运行模型,Docker 或 network,不替代 MSI fresh reference 回归.

## Quick Start

```bash
uv run --project runner pytest tests/unit/tasks/terminal_bench_verifier_assets -q
```

Task fixtures 使用 `tasks/agtasks/` 的稳定 ID.原声明/Dockerfile 的 evidence 通过导入记录中的原文校验,适配后的打包文件另有严格差异检查.
