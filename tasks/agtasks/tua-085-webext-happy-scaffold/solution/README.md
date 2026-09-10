# Web-extension Reference

本 reference 生成 manifest 并复制四份固定模板,属于 `gold_acceptance`,不模拟浏览器或网站操作.

## Quick Start

在专用 reference container 中运行:

```bash
bash /solution/solve.sh
```

在 Host 的隔离目录检查输出:

```bash
TUA_SANITY_ROOT=/tmp/effbench-webext-reference python3 workloads/tua-bench/085-webext-happy-scaffold/solution/solve.py
```

## Entry Points and Boundary

- `solve.sh` 调用 `solve.py`,输出 `/app/happy-extension`;`TUA_SANITY_ROOT` 可重定位输出根目录.
- `solve.py` 仅修改 upstream 的 `fetch`,通过 `verifier_assets.resolve_asset(url)` 校验本目录
  `assets/manifest.json` 与四份模板,不联网,不使用 `/tmp` 下载缓存或 private `tests/`.
- `verifier_assets.py` 复用 workload-local stdlib resolver,未知 URL,缺失/损坏文件与 symlink 均拒绝.
- `solve.upstream.py` 按 byte 保存原代码,仅用于审计,不是当前 entry point.

本目录仅在 reference validation 时注入,不得复制进 Agent image 或正式 Agent workspace.
JS 来源与修订范围见 [Provenance](../evidence/js-gold-v1/README.md).
