# llm-inference-batching-scheduler Verifier Tests

本 directory 保留 pinned Terminal-Bench 2 Verifier semantics.这些文件仅在 Agent execution 结束后由 Runner 注入 target container.

## Files

- `__init__.py`:Official private fixture,由 reward assertions 读取.
- `cost_model_for_tests.py`:Official private fixture,由 reward assertions 读取.
- `test.sh`:Harbor-compatible Verifier entry point 和 reward protocol.
- `test.upstream.sh`:Byte-preserved official dependency bootstrap 和 pytest invocation.
- `test_outputs.py`:Official `llm-inference-batching-scheduler` reward assertions.
