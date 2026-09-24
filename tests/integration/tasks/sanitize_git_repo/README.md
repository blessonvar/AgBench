# Sanitize Git Repository Integration Tests

Uses temporary Git repositories to verify the private baseline boundary.

- `test_baseline.py`: pinned commit/tree/bytes/modes/symlinks, unchanged worktrees with retained or
  rebuilt history, rejection of changed clean files, deletions/renames/type changes/new tracked files,
  invalid baselines/repos/symlink parents, submodule rejection, original secret assertions, provenance,
  manifests, and exclusion of private fixtures from builds.
- `repository` fixture: temporary regular/executable/symlink/contaminated files with an external baseline.
- `test_container.py`: opt-in immutable-image container, 2 CPUs/2 GiB, actual reference before private
  tests, rewards 1/1/0 for original history/equivalent rebuilt history/changed clean file, with logs,
  identity, timing, baseline export, and guaranteed own-container cleanup.

Untracked files keep the original diff boundary. Index-only changes and unmerged index entries are
allowed if the worktree is unchanged. Removed worktree files for newly tracked paths are allowed;
untracking existing baseline files is rejected. Byte/mode checks reject hidden changes under
assume-unchanged, skip-worktree, or core.fileMode=false. Contaminated files remain subject to original
secret-removal and replacement assertions. Default tests require Git, not Docker. Optional container
tests build/pull nothing and call no Agent. Use a new `--basetemp` because pytest clears it.

## Commands

```bash
uv run --project runner pytest tests/integration/tasks/sanitize_git_repo
```

```bash
AGBENCH_TEST_SANITIZE_IMAGE=agbench/tb2-sanitize-git-repo:dev \
  uv run --project runner pytest tests/integration/tasks/sanitize_git_repo/test_container.py \
  --basetemp /tmp/agbench-sanitize-validation-UNIQUE
```

The pinned baseline files are checked against the current release inventory, independently of Git history.
