# tb2-sanitize-git-repo Verifier

The Runner injects this directory after Agent execution. It must not enter the environment image,
Agent workspace, or architecture MCP bundle. `test.sh` implements the task's existing scoring protocol.

## Quick Start

In a disposable task container, after the Runner has injected `/tests` and created `/logs/verifier`,
run the verifier from the workspace declared in `task.yaml`:

```bash
bash /tests/test.sh
```

Rewards are written to `/logs/verifier/reward.txt`. Use the Runner for normal experiments.

## Files

- `baseline.json`: Pinned trusted Git-tree baseline, separate from the Agent worktree.
- `baseline.py`: History-independent Git worktree verification.
- `process.py`: Private expected data or verifier helper.
- `ray_cluster.yaml`: Private expected data or verifier helper.
- `rw_v2_fasttext_openhermes_vs_rw_v2_bigram_0.1_arcade100k.json`: Private expected data or verifier helper.
- `test.sh`: Verifier entry point and reward protocol.
- `test.upstream.sh`: Upstream bootstrap retained for comparison; not the active entry point.
- `test_outputs.py`: Task scoring assertions.
- `upstream_test_outputs.py`: Upstream assertions retained for executable-equivalence regression tests.

## Baseline API

`baseline.build_baseline(repository, commit)` exports a trusted commit's tracked paths, modes, and
hashes. `baseline.assert_worktree_unchanged(repository, baseline_path, allowed_paths)` checks actual
worktree bytes/types/executable modes, skipping only paths covered by separate secret assertions.
The fixture has schema version 1, `source.commit`, `source.tree`, and a `files` mapping from POSIX
paths to `{mode, sha256}`; modes are 100644, 100755, or 120000. Never regenerate from an Agent-modified
repository. The checked-in baseline pins 538 files and survives removal of old Git commits.

To inspect a trusted initial repository from the project root:

```bash
python3 tasks/agtasks/tb2-sanitize-git-repo/tests/baseline.py \
  /path/to/trusted/dclm d6987af002b122fef54bc0be402062c76488a4d9
```

Unrelated changed/deleted paths or new tracked files fail; ordinary untracked files are ignored.
Secret-removal/exact-replacement assertions are unchanged; this is not a full-history secret scan.
