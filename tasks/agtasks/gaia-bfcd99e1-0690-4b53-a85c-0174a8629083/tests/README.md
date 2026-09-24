# gaia-bfcd99e1-0690-4b53-a85c-0174a8629083 Verifier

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

- `expected_answer.txt`: Private exact-match ground truth.
- `test.sh`: Verifier entry point and reward protocol.
