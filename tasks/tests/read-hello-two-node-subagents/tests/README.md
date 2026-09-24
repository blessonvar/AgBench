# Read Hello Two Node Subagents Verifier Tests

- `test.sh`: run the standard-library verifier and write Harbor reward.
- `test_output.py`: executable or pytest-collected comparison of final response with private expected output.
- `ground-truth.txt`: verifier-only expected content, ordered by node for two-node fixtures.

The single-node comparison ignores trailing line endings. These checks do not validate delegation
or tool-routing traces; those belong to Runner/architecture tests.
