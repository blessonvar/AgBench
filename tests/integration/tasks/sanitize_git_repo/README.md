# Sanitize Git Repository Integration Tests

该目录通过真实临时 Git repository 验证 `sanitize-git-repo` 的 private baseline boundary.

- `test_baseline.py`:核对 pinned commit/tree,file bytes,Git modes 和 symlink targets;验证保留 history
  或重建独立 root 并清除原 Git objects 后,正确 worktree 均能通过.未污染文件的内容修改,删除,
  rename,mode/type 或 symlink target 变化,以及 worktree 中仍存在的新增 tracked file 均失败.同时检查缺失或无效
  baseline,无效 Git repository 和 symlink parent 会拒绝验证,baseline generation 拒绝 submodule,
  并直接执行原 secret removal 和 exact replacement assertions.检查已入库 fixture provenance,
  manifest hashes,build context 不含 private fixture,以及原两项 assertions 的逐字保留.
- `repository` fixture:在 `tmp_path` 建立 regular file,executable,symlink 和污染文件,将 baseline
  保存在 repository 外部,不依赖网络或固定 Host 路径.
- `test_container.py`:显式启用时用已存在 image 的 canonical ID 创建独立 `bridge` container,
  限制 `2 CPUs` 和 `2 GiB`.先执行真实 reference solution,再注入 private tests,依次验证原 history,
  独立 root 且旧 objects 被清除的相同 worktree,以及非污染文件修改负例的 reward 为 `1,1,0`.
  同时核对 initial HEAD 和导出的 baseline;每步 stdout,stderr,reward,时间和 image metadata 保存在
  `tmp_path`,最终只停止本测试创建的 container.

Untracked files 继续沿用原 `git diff` boundary,不参与未污染文件比较.Unmerged index 或 index-only
修改在 worktree 未改变时仍允许;新增 tracked path 的 worktree file 已删除时也允许.已有文件仅
移除 tracked status 则失败.直接读取 bytes/mode 会拒绝被 `assume-unchanged`,`skip-worktree` 或
`core.fileMode=false` 隐藏的实际修改,这是明确记录的检查加强.污染文件只在 baseline 比较中豁免,
仍须通过原 secret removal 和 exact replacement assertions.

## Quick Start

```bash
uv run --project runner pytest tests/integration/tasks/sanitize_git_repo
```

默认只需要本地 Git 和 Runner dev environment,不启动 Docker.可选 real-container validation:

```bash
AGBENCH_TEST_SANITIZE_IMAGE=agbench/tb2-sanitize-git-repo:dev \
  uv run --project runner pytest tests/integration/tasks/sanitize_git_repo/test_container.py \
  --basetemp /tmp/agbench-sanitize-validation-UNIQUE
```

`--basetemp` 必须使用新的独立目录,pytest 会清理其内容.Docker Test 不 build 或 pull image,
不执行付费 Agent,不修改原 workload directory 或已有实验 container.每步有超时,
失败时仍在 `finally` 停止独立 container.
