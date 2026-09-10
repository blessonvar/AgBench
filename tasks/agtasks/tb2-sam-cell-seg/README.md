# Terminal-Bench 2 sam-cell-seg

本 workload 从 pinned `terminal-bench-2` commit `69671fbaac6d67a7ef0dfec016cc38a64ef7a77c` 确定性导入.
`instruction.md` 使用 `sam-named-flags-v1` 澄清四个 required named flags 和输出 CSV file.
`instruction.upstream.md` 按 byte 保留原 instruction;`task.toml`,`environment/`,`solution/`
和 `tests/` 的既有边界保持不变,不修改 MobileSAM 算法要求或 hidden assertions.
`task.yaml`,`Dockerfile.effbench` 和 workload-local MCP 是 Effbench adapter.
`tests/test.upstream.sh` 保留official bootstrap;`tests/test.sh`只移除runtime dependency downloads并执行相同assertions.

## Execution Environment

Workspace 使用 `network: bridge`.允许 runtime 下载和安装依赖,下载时间属于 task execution.
新配置应单独保存结果;历史 upstream oracle 通过不等于此环境已完成 reference validation.

默认 `python`,`python3`,`pip` 和 Verifier 子进程共用 `/opt/effbench/verifier` venv.
Image build 已预装 SAM dependencies;修改后必须 rebuild,不能仅复用旧 image.

## Validation

2026-09-08 在 MSI 对当前 instruction revision 完成 3 次 fresh-container reference→Verifier,
每轮 `9 passed`,reward=`1`.原 reference 先生成脚本并在公开 demo 上执行真实 MobileSAM
inference,随后才注入未修改的 private tests.使用 4 CPU,8 GiB,no swap,`network: bridge`,
无 GPU 或 LLM calls;三个 container 已清理.这不是 Agent E2E,旧结果没有计入本次 passes.

已验证 image 为 `sha256:09c0ab4966d676058a16caa2e1665e50cdcf0833f3a0155093af8c19ae903054`.
完整 build context,source hashes,各轮日志与部署备份见
[Readiness Evidence](evidence/readiness-20260908-lpas0y/README.md).

2026-09-08 在 MSI 对旧 instruction 对应的环境重建 image 并完成一次 reference validation:默认 Python 和 child Python 的
dependency smoke 通过,原 Verifier `9 passed`,reward=`1`.实际 image 为
`sha256:df441aeb66b749a5aabe787915afac43f2fc1f9c4c882ee18dc24d741490451a`.
MSI evidence: `results/tbfix-0908/reference-sam/`;build log 和 Agent pilot 另存于同一结果目录.
Flash pilot reward=`0`:脚本使用 positional arguments,但 Verifier 使用 named flags,
导致启动失败及输出缺失,不是 dependency failure.本 revision 只澄清该 CLI 歧义,不回溯修改
历史 reward 或评分规则.Evidence: `results/tbfix-0908/runs/tf08-sam-a1/verifier/stdout.log`.

## CLI Contract

`/app/convert_masks.py` 必须支持 required `--weights_path`,`--output_path`,`--rgb_path` 和
`--csv_path`.`--output_path` 是完整的输出 CSV 文件路径,不是目录.可执行 demo invocation 见
`instruction.md`;参数要求与现有 reference 和 hidden Verifier 调用一致.

Importer 只对固定 upstream instruction SHA256 重放此修订,保留原 source tree digest.
静态回归见 `tests/unit/research/terminal_bench_2_selection/test_import_workloads.py`.

## Import Status

Status: `ready`.当前 revision 的 `oracle_validation_passes` 为 `3`,blockers 为空.
Fresh import 仍保持 `staged/0`,不会继承本次 image-specific validation.

## Quick Start

```bash
uv run --project runner effbench run \
  workloads/terminal-bench-2/sam-cell-seg/task.yaml \
  --agent agents/pi-native/agent-deepseek.yaml \
  --build
```

## Public Entry Points

- `task.yaml`:Effbench workload declaration.
- `instruction.md`:澄清后的 Agent-visible CLI contract.
- `instruction.upstream.md`:Byte-preserved upstream instruction,供 source/revision 审计.
- `environment/Dockerfile.effbench`:保留 upstream build 并注入 pinned Pi native MCP runtime.
- `mcp/`:workload-local `read`,`bash`,`edit`,`write` MCP source.
- `tests/test.sh`:未削弱的 Harbor-compatible Verifier.
- `import-manifest.json`:source digest,generated file hashes,status 和 blockers.
