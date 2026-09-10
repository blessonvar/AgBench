# MCP Unit Tests

- `startup-deadline.test.mts`:验证root deadline消费与subagent隔离,MCP initialization和分页
  discovery共用剩余预算,以及预算耗尽后的request阻止和connection cleanup.使用mock SDK,
  不连接Docker或model provider.
- `tool-execution.test.mts`:验证显式execution timeout,取消传递,非法timer拒绝和typed image映射;
  text-only模型收到未交付图像的提示,不收到base64文字.

## Run

```bash
pnpm --filter @agbench/pi-mcp-adapter test
```
