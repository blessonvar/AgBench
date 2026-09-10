# Agent Container Runtime

本目录包含Runner-controlled Agent container process wrappers.这些scripts属于benchmark runtime,
不属于被测Agent extension.

## Responsibility Boundary

- `pi-wrapper.mjs`:为一个Pi worker创建独立stdio和FD 3,并把stderr与subagent events序列化为
  Runner可收集的framed stream.
- `pi-service.mjs`:作为长期Agent service的idle PID 1;不持有attempt state,不启动Pi,也不处理
  MCP requests.

每个service-mode attempt由Host Runner执行独立`docker exec --interactive`,并在该exec中启动
`pi-wrapper.mjs`.不同workers具有独立process FD table.

## Quick Start

通过Runner管理Service,不要直接调用wrapper:

```bash
uv run --project runner agbench agent-service start \
  --agent agents/sl/agent.yaml

uv run --project runner agbench agent-service status \
  --agent agents/sl/agent.yaml
```

## Key Invariants

- Agent image不包含Docker CLI,也不挂载Docker socket.
- `pi-service.mjs`不复用Pi session或model context.
- `pi-wrapper.mjs`为每个worker单独创建FD 3.
- Runner通过`AGBENCH_PI_STARTUP_DEADLINE_FILE`指定read-only `pi-startup.json`.
  Wrapper读取其`deadline_monotonic_ns`并通过`AGBENCH_PI_STARTUP_DEADLINE_NS`交给Pi extension,
  不向child暴露file环境变量;extension消费deadline后删除变量,避免subagent继承root预算.
- Service必须通过Agent declaration和resolved image ID fingerprint验证后才能复用.
