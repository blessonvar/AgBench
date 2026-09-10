# Verifier Tests

`test.sh` 保留 upstream execution-based verification boundary.其余 files 是private expected outputs,fixtures 或 assertions,只在 Agent execution 后注入.

## Private Asset Boundary

`verifier_assets.py` 使用 stdlib 按 exact URL 读取 `assets/manifest.json` 固定的私有文件,
校验 size/SHA256 并拒绝 symlink/path traversal;不再使用 network fallback 或 Agent 可写的
`/tmp` cache.保留原 comparison 与原 missing-input 恢复行为,不把恢复改成新评分规则.
`test.sh` 先执行静默 `python3 /tests/verifier_assets.py --check`,失败时非零退出且不写 reward,
之后才进入原评分路径.本次缓存 revision 暂为 `staged/0`,前述成功记录属于此前检索实现.

```bash
python3 /tests/verifier_assets.py --check
```

缓存仅由 Host 在 Agent 完全结束后注入,禁止复制进公开 image/MCP/tools目录.
回归位于 `tests/unit/workloads/tua_verifier_assets/`,包括未知URL/缺失/损坏/路径安全,
实际 test.sh 的 infrastructure failure,以及只替换检索层的完整 scoring AST 不变检查.
