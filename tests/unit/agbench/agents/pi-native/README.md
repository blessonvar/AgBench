# Pi Native Unit Tests

`organization-budget.test.mts` checks continued accounting without default cumulative caps and
opt-in assistant-only accounting, post-stop tool/request blocking, and cloud limits. `provider.test.mts`
checks custom model/compatibility metadata and invalid-limit rejection before registration. No providers are called.

## Commands

```bash
node --experimental-strip-types --test tests/unit/agbench/agents/pi-native/*.test.mts
```
