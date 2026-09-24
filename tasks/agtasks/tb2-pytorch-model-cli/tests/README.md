# tb2-pytorch-model-cli Verifier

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

- `assets/`: Private verifier assets and dependencies; never part of the Agent image.
- `mnist_assets.py`: Hash, size, path, and IDX validation before scoring.
- `private_mnist.py`: Private test-split loader preserving torchvision sample/transform semantics.
- `test.sh`: Verifier entry point and reward protocol.
- `test.upstream.sh`: Upstream bootstrap retained for comparison; not the active entry point.
- `test_outputs.py`: Task scoring assertions.
- `upstream_test_outputs.py`: Upstream assertions retained for executable-equivalence regression tests.

## MNIST Boundary

Only the original test split is used. `PrivateMNIST` preserves torchvision loader, transforms, and
sample order while enforcing `download=False` and a private root. All expected predictions and
thresholds are unchanged. Missing/corrupt assets fail before pytest and remove stale rewards.
See [Asset Sources](assets/README.md).
