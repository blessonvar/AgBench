# Pi Native Unit Tests

`organization-budget.test.mts` 验证默认不设累计 token 阈值时持续记账,以及显式 opt-in limits 的
assistant-only accounting,停止后的工具和请求阻断与 cloud cap.不调用 provider.

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/pi-native/*.test.mts
```

`provider.test.mts` 验证自定义 model/compatibility metadata 和无效限额在注册前失败.
