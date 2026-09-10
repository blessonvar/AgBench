# Pi RPC Integration Tests

该目录验证 AgBench Runner 和 JSONL child process 之间的真实 subprocess boundary,
使用 `runtime/pi/container/pi-wrapper.mjs` 的实际 wrapper.

## Test Files

- `fake_pi_rpc.py`:提供deterministic `get_state`,`echo`,`prompt`和`abort` commands,并支持startup deadline观察,readiness无响应,stdout和dedicated subagent FD failure modes.
- `test_pi_rpc.py`:验证共享deadline的Host file到container wrapper传播,spawn耗时不重置预算,readiness超时,JSONL command,event recording,framed stderr,FD 3 subagent events,prompt lifecycle和failure behavior.

Fixtures 不调用 model provider,不加载真实 Pi,也不访问 Docker daemon.

## Run

从 repository root 执行:

```bash
uv run --project runner pytest \
  tests/integration/runner/pi_rpc/test_pi_rpc.py
```
