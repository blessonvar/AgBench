# Validation

## Release Cleanup Checks

Task contracts, task unit tests, and the Sanitize Git integration suite completed with
289 passed and 5 skipped. These checks cover current file integrity, provenance, task deployment,
private caches, diagnostics, scoring/reference boundaries, and history-independent Git verification.
Skipped checks require optional parser dependencies or explicit Docker setup.
The panel build dry run resolved all 60 images. Local Markdown links and English text checks passed;
`git diff --check` reported no whitespace errors.

```bash
runner/.venv/bin/python -m pytest -q tests/contract/tasks tests/unit/tasks \
  tests/integration/tasks/sanitize_git_repo
runner/.venv/bin/agbench panel build --dry-run
```

Historical log assertions were removed with the archived logs. Current task-file hashes are checked
against `tasks/agtasks/release-manifest.json`; source manifests retain upstream identity and adaptations.
Fixed scoring digests were migrated to English documentation only after comparing original expected
hashes and executable equivalence. No scoring assertion, instruction, input, or ground truth was changed
by release cleanup. Asset metadata no longer links to removed development logs.

## Other Checks

```bash
uv run --project runner pytest tests/unit/agbench/runner tests/contract/agents
node --experimental-strip-types --test \
  tests/unit/agbench/agents/*/*.test.mts tests/unit/agbench/runtime/pi/*.test.mts
pnpm check
```

Integration prerequisites are documented under each test directory. A build plan is not an image
build. No complete Docker rebuild, GPU acceptance, model call, or full panel experiment was performed
as part of this cleanup.

The Agent and runtime Node unit suite passed all 142 tests after updating the architecture-copy
harness to collect every registered tool. It checks CL's `execute_local` and LC's `consult_cloud`,
`run_check`, and `report_check`, and rejects duplicate registrations. This test correction changes
no runtime behavior or scoring logic.

## Known Limitations

The old QEMU import-receipt mismatch concerned a removed development snapshot; current packaging
is covered by release inventory and deployment contracts.

The Runner relies on creation permissions for public MCP bundles. Start setup and experiments with
`umask 0002`; existing restrictive caches need targeted repair. MCP gateway stderr persistence remains
unchanged. AgBench's original code and documentation use the [MIT License](../LICENSE); imported
task and asset terms remain applicable. See [Release Boundary](RELEASE-BOUNDARY.md).
