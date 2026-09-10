# Verifier Tests

`test.sh` 保留 Harbor-compatible score boundary.`test_outputs.py` 保留原评分条件,
`diagnostics.py` 只增加 private evidence,不承担评分,不引入跨 workload imports 或额外依赖.

## Quick Start

在完成 Agent 的 workload container 内,由 Runner 晚注入此目录后运行:

```bash
bash /tests/test.sh
```

## Evidence Boundary

- `/logs/verifier/reward.txt` 仍只含原 numeric reward.
- `checks.json` 位于 `EFFBENCH_VERIFIER_LOG_DIR` 或默认 `/logs/verifier`,包含
  原结果,首个失败 property/actual/expected,以及实际比较文件的 SHA256 和 size.
- diagnostics 的写入/序列化失败不改变原结果或异常,不写 score stdout.这是 bounded
  evidence:最多保留最近 100 条,结构最多 100 项/8 层,string 最多 4000 characters;
  大于 64 MiB 的文件记录 size 和 hash-skipped 状态,实际读取最多 64 MiB + 1 byte;
  拒绝 symlink/non-regular file,读取期间变化不输出误导性完整 hash.不是完整 artifact 的替代品.
- `/logs/artifacts` 保存 Verifier 阶段产物,不是 Agent 终态快照;即使 evaluation 抛异常也在 finally 尝试保存.
  Runner 必须另行导出此目录,不能仅下载 `/logs/verifier`.
- `observed` 保持原 metric 返回值/异常,`comparison` 记录原结构 equality,
  `failure` 返回原有的 0,`metric` 不改变 multi-metric 聚合,`preserve` 隔离保存错误.
- private tests/GT 只在 Agent 结束后注入.原 reference 仍为 gold acceptance,
不是 input-to-output solution validation;没有放宽 range,geometry 或 template 比较.

Regression tests 位于 `tests/unit/workloads/tua_diagnostics/`,覆盖原评分 AST,返回值,
异常,首个差异及 artifact 保存.当前 revision 已在 MSI 完成 baseline=0 和三轮 gold acceptance=1,不等于真实 Agent 操作 E2E;
证据见 [Validation](../evidence/diagnostics-validation-20260908/README.md).

## Private Asset Boundary

`verifier_assets.py` 使用 stdlib 按 exact URL 读取 `assets/manifest.json` 固定的私有文件,
校验 size/SHA256 并拒绝 symlink/path traversal;不再使用 network fallback 或 Agent 可写的
`/tmp` cache.保留原 comparison 与原 missing-input 恢复行为,不把恢复改成新评分规则.
`test.sh` 先执行静默 `python3 /tests/verifier_assets.py --check`,失败时非零退出且不写 reward,
之后才进入原评分路径.旧 cache 验收记录不自动证明新的 JS gold revision 正确.

```bash
python3 /tests/verifier_assets.py --check
```

缓存仅由 Host 在 Agent 完全结束后注入,禁止复制进公开 image/MCP/tools目录.
回归位于 `tests/unit/workloads/tua_verifier_assets/`,包括未知URL/缺失/损坏/路径安全,
实际 test.sh 的 infrastructure failure,以及只替换检索层的完整 scoring AST 不变检查.

## JS Gold Revision

`tua085-js-gold-v1` 只修复 background/popup 两个 expected JS 的错误 HTML 内容,
不改 `test_outputs.py`,`test.sh` 或 metric implementation.对应 manifest 明确标注
`approved_google_drive_recovery`,其他 HTML/CSS bytes 不变.未引用的旧 warning blobs 仅供审计.
新 revision 必须通过三轮离线 gold acceptance,旧 HTML 输出拒绝和缓存损坏检查才能标记 ready.
来源与状态见 [JS Gold Evidence](../evidence/js-gold-v1/README.md).
