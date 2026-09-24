# Pi RPC Integration Tests

Exercises real subprocess transport with `runtime/pi/container/pi-wrapper.mjs`.

- `fake_pi_rpc.py`: deterministic state/echo/prompt/abort commands, startup deadline observation,
  unresponsive readiness, and stdout/subagent-FD failure modes.
- `test_pi_rpc.py`: Host deadline-file propagation, non-resetting spawn budget, readiness timeout,
  JSONL commands, events, framed stderr, FD 3, prompt lifecycle, and failure handling.

No provider, real Pi, or Docker daemon is used.

## Commands

```bash
uv run --project runner pytest \
  tests/integration/runner/pi_rpc/test_pi_rpc.py
```
