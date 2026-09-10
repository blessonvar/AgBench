# sanitize-git-repo Verifier Tests

本 directory 提供 `host-baseline-v1` Verifier.这些 private files 仅在 Agent execution 结束后由
Runner 注入 target container,不进入 Agent image 或 MCP discovery.

## Files

- `process.py`:Official private fixture,由 reward assertions 读取.
- `ray_cluster.yaml`:Official private fixture,由 reward assertions 读取.
- `rw_v2_fasttext_openhermes_vs_rw_v2_bigram_0.1_arcade100k.json`:Official private fixture,由 reward assertions 读取.
- `test.sh`:Harbor-compatible Verifier entry point 和 reward protocol.
- `test.upstream.sh`:Byte-preserved official dependency bootstrap 和 pytest invocation.
- `test_outputs.py`:保留原 secret removal 和 exact replacement assertions,用独立 baseline 检查无关文件.
- `upstream_test_outputs.py`:Byte-preserved 原 Verifier,仅供审计,不由 `test.sh` 执行.
- `baseline.json`:从原 baseline commit 固定导出的 538 个 tracked files,不是 Agent 最终状态的快照.
- `baseline.py`:从可信 Git tree 生成 fixture,并检查最终 worktree,只依赖 Python standard library 和 Git CLI.

## Quick Start

从可信 initial repository 核对 fixture,仅输出到 stdout,不得从 Agent 修改后的 repository 重建:

```bash
python workloads/terminal-bench-2/sanitize-git-repo/tests/baseline.py \
  /path/to/trusted/dclm d6987af002b122fef54bc0be402062c76488a4d9
```

在 Runner 已注入 `/tests` 并创建 `/logs/verifier` 后,从 `/app/dclm` 执行 `bash /tests/test.sh`.
Reward protocol 不变: `/logs/verifier/reward.txt` 为 `1` 或 `0`.
Regression tests 和真实 Docker reference validation 入口见
[Integration Tests](../../../../tests/integration/workloads/sanitize_git_repo/README.md).

## Schema and Public Entry Points

`baseline.json` 的 `schema_version` 为 `1`;`source.commit` 和 `source.tree` 固定来源,
`files` 按 repository-relative POSIX path 映射到 `{mode, sha256}`.Mode 仅允许 `100644`,
`100755`,`120000`;hash 分别来自 blob bytes 或 symlink target bytes,不包含文件内容.
固定 tree 为 `5b2ae5218a5fbb703e11a7f9e09c6ad33d42f1c0`.

- `baseline.build_baseline(repository, commit)`:显式读取可信 commit,返回可序列化 mapping.
- `baseline.assert_worktree_unchanged(repository, baseline_path, allowed_paths)`:跳过由其他
  assertions 检查的污染文件,对其余路径比较实际 bytes,type 和 executable mode.不读取旧 commit
  objects;fixture 缺失或无效时失败,不降级或跳过.

Baseline 中的无关路径必须仍然 tracked.新增 tracked 且存在的文件失败,普通 untracked 文件忽略;
index-only 修改恢复为正确 worktree 后允许通过.比较不受 Git normalization,`core.fileMode`,
`assume-unchanged` 或 `skip-worktree` 影响,比原 Git diff 的这些边界更严格.

## Validation

2026-09-08 在 MSI 对 image
`sha256:1400d6f133996e69462438fcc6be5c3b475dcf78f8d6dea45717aca7a5df35d1`
执行真实 reference 和 late private-test injection,未调用 Agent 或重跑正式实验.

| Case | Reward |
| --- | --- |
| 原 reference solution,保留 history | `1` |
| 相同 worktree,重建独立 root 并 GC,确认旧 baseline commit 不存在 | `1` |
| GC 后继续修改一个非污染文件 | `0` |

本地相关回归为 `98 passed, 1 skipped`;skipped 的 Docker Test 在 MSI 单独执行为 `1 passed`.
Raw logs 和每步 Verifier artifacts 保存于
`results/sanitize-git-baseline-validation-20260908/`,该 directory 不纳入 Git.
验证仅使用临时 container,结束后已移除;这不是对历史失败 attempt 的重新评分.
