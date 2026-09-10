# Pi Runtime Unit Tests

`persistent-child.test.mts` 使用受控 RPC process fixture 验证持续 session 的阶段复用,稳定 identity,
事件顺序,逐阶段 usage,compaction 完成边界,外部取消,有界 shutdown 和不可恢复错误.
不调用模型或依赖 Docker.真实 Pi 与 architecture 交接行为由 CL/LC Integration Tests 覆盖.
`read-only.test.mts` 验证共享无工具 guard,与 LC 自己的 Cloud 权限无关.

```bash
node --experimental-strip-types --test tests/unit/agbench/runtime/pi/*.test.mts
```
