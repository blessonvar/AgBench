# Private Verifier Assets

Eleven TUA tasks use task-local cached gold assets; TB2 MNIST CLI uses the original two test IDX files.
`tests/assets/manifest.json` records sources, sizes, and hashes. These files are injected after Agent
termination, never copied into the task image or exposed through architecture tools.

## Boundaries

TUA resolvers use exact registered URLs and validate paths, sizes, and SHA256. Missing/corrupt/untrusted
caches fail before scoring with a nonzero exit and no reward, clear stale rewards, and do not fall back
to network downloads. Infrastructure failure is distinct from a valid task reward of zero.

MNIST uses only the original test split with unchanged sample order, transforms, predictions, and
thresholds. `download=False` and a private root avoid Agent-writable `/app/data`. See
[MNIST Assets](../tasks/agtasks/tb2-pytorch-model-cli/tests/assets/README.md).

TUA079 retains original-audio recovery and metadata-only scoring; PCM integrity was not added to its
verifier. TUA085's recovered JS provenance is recorded in its asset manifests. Reference templates live
separately under `solution/assets/`; formal Agents receive neither references nor private gold.
See [Task Adaptations](WORKLOAD-REPAIRS.md).

## Checks

After private tests have been injected into a disposable task container:

```bash
python3 /tests/verifier_assets.py --check  # TUA cached assets
python3 /tests/mnist_assets.py             # MNIST CLI assets
```

Run only the command applicable to the selected task. Host unit tests exercise actual resolvers,
corrupt/missing assets, unsafe paths, stale rewards, and preserved scoring boundaries:

```bash
runner/.venv/bin/python -m pytest -q tests/unit/tasks/tua_verifier_assets \
  tests/unit/tasks/terminal_bench_verifier_assets
```

These checks do not replace building and testing the current task images. Build/reference downloads
and Agent retrieval are separate from private asset resolution; not every task or build is offline.
