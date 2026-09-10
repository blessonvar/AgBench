# TUA Verifier Diagnostics Tests

`test_diagnostics.py` 验证四个 workload 的 private diagnostics,包括 first diff,GT hashes,
不可写日志目录,原异常,原分数及 085 的 finally artifact 保存.真实 comparator 函数从源码
抽取,Office object 和外部依赖用 fakes 隔离,不安装 GUI/audio dependencies,不启动 container.

AST digest 固定改动前的评分函数;仅去掉新增诊断后必须匹配.此检查不能替代真实 Office
artifact 的 E2E,也不把 gold acceptance 当作 input-to-output solution validation.
该文件以固定hash保留原联网 MSI image preflight,三轮 fresh gold acceptance,未求解 baseline
和未修改runtime source hashes;010 的先前 TLS 失败必须保留,不得隐藏重试.新增私有缓存
只允许 `staged/0` 或有新离线evidence及current source hashes支持的 `ready/3`,不得挪用历史验证.
检索入口变更的全module AST/shell约束由相邻 `tua_verifier_assets/` Tests补充,原评分AST不放宽.
085 的获批 JS gold revision 保留原 reference 备份 SHA,active reference 只允许 `fetch` body
不同;其余 reference AST 和评分边界仍保持不变,新 readiness 不沿用旧 HTML gold 验收.

```bash
UV_CACHE_DIR=/tmp/effbench-tua-test-cache uv run --no-sync --project runner pytest tests/unit/tasks/tua_diagnostics
```

Task fixtures 使用 `tasks/agtasks/` 的稳定 ID.原声明/Dockerfile 的 evidence 通过导入记录中的原文校验,适配后的打包文件另有严格差异检查.
