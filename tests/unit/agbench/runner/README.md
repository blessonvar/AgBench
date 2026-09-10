# AgBench Runner Tests

该目录验证 AgBench Runner runtime modules 的 observable behavior 和 responsibility boundary.

## Test Organization

- `test_agent.py`:验证 Agent schema v3,architecture MCP bundle 与 exact tools,container declaration,environment allowlist 和 Runner-controlled Pi RPC command.
- `test_agent_container.py`:验证 Agent container create,attach,mount,deadline file environment,log rotation 和 cleanup boundary.
- `test_agent_service.py`:验证长期 Agent service identity,fingerprint(含 MCP image ID 与完整配置),lifecycle,log rotation 和 per-attempt deadline routing.
- `test_mcp_gateway.py`:验证 Host-trusted node routes,architecture MCP command,task workspace,container identity 和 capability configuration.
- `test_attempt.py`:验证完整single-attempt stage order,Agent container create/remove,state snapshot,metrics artifact,两种Agent mode的startup deadline path,timeout propagation和failure cleanup,包括service mode成功/失败后的pi-startup.json清理,以及预热 MCP image 与 service 不匹配时在启动 task 前拒绝.
- `test_cli.py`:验证Agent service commands,execution mode routing和finite/no-timeout controls.
- `test_workload.py`:验证 task schema v2,path resolution,workspace,single-node 和 multi-node declaration,以及拒绝旧 task-owned MCP configuration.
- `test_runtime_config.py`:验证 architecture tools 注入 authority-free schema v2,Gateway endpoint,public nodes 和 atomic JSON output.
- `test_docker.py`:验证 Docker build/run/stop commands,所有 task nodes 的 architecture MCP 只读挂载,container identity,writable-layer state 和 partial-start rollback.
- `test_mcp_bundle.py`:验证 immutable image cache,并发提取与原子发布,入口完整性,以及清理失败不覆盖原始异常或发布半成品.
- `test_verifier.py`:验证 shared Verifier target selection,private payload injection,default-user permission boundary,reward protocol,correctness failure,timeout artifacts 和诊断失败不改变 reward.
- `test_artifacts.py`:验证 streaming export 的 size/entry/time limits,SHA256,路径逃逸和链接拒绝,以及部分失败保留完整产物.
- `test_events.py`:验证 observation timestamp,source identity,global sequence,raw event preservation 和 exclusive JSONL output.
- `test_metrics.py`:验证per-call timing,organization-wide LLM sum/union,cache-aware tokens,USD cost,logical payload hashes,redundancy,parallel subagent overlap,持续 child 的多阶段 active intervals/parent links/compaction usage,和JSON string内Unicode line separator边界.
- `test_experiment.py`:验证full-panel image preflight,持续补位concurrency,Agent deadline propagation,startup budget metadata,执行前CONFIGURATION.md和experiment artifact linkage,以及所有 attempts 复用测量前准备的 MCP bundle.
- `resources/`:验证 cgroup raw counters,resource JSONL contract 和 derived system metrics.

Docker daemon,Pi RPC process 和 shared Verifier container 的真实 boundary 保留在 `tests/integration/`.

## Fixture Rules

Unit Tests 使用 pytest `tmp_path` 创建最小 workload fixtures.

Fixtures 不依赖:

- repository 中的真实 workload.
- Docker daemon.
- model provider.
- Pi installation.

需要验证 repository 内真实 workload 时,应放入 `tests/integration/` 或 `tests/acceptance/`,避免 Unit Tests 同时承担 schema validation 和 repository conformance.

## Run

从 repository root 执行全部 Runner Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner
```

只执行 workload Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner/test_workload.py
```

只执行 Agent configuration Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner/test_agent.py
```

只执行 Attempt orchestration Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner/test_attempt.py
```

只执行 runtime configuration Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner/test_runtime_config.py
```

只执行 Docker lifecycle Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner/test_docker.py
```

只执行 event collection Tests:

```bash
uv run --project runner pytest \
  tests/unit/agbench/runner/test_events.py
```

`test_cli.py` 还验证显式 project root,子目录定位和移除 report command 的边界.

`test_agent.py` 还验证 model/static environment 模板展开和必填环境变量缺失时的失败边界.

- `test_models.py`:验证 profile 切换同步影响 local/cloud/serving,能力验证和组织层覆盖拒绝.
- `test_serving.py`:验证设备 env 与模型参数分别注入 Compose,不执行 Docker.

- `test_device.py`:统一 env 语法,覆盖 Host 值,派生 endpoint,显式相对模型目录与 cwd 隔离及无隐式回退,以及环境恢复.
- `test_panel.py`:真实 panel dry-run,image 去重,构建前冲突检测和失败停止.
- `test_cli.py` 还验证所有入口共享 device env,以及 panel build 不依赖 Agent/model 配置.
