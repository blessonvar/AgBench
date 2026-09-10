# Fix Git Verifier Tests

- `test.sh`:调用 image 内预装的 pytest,并写入 Harbor-compatible `reward.txt`.
- `test_outputs.py`:保留 upstream Verifier 的两个 content checks,验证 detached commit 中的 changes 已恢复到 current worktree.

