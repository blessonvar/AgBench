# Private Verifier Assets Audit

本页记录 2026-09-09 对正式 60-task panel 的 Verifier retrieval 审计和 private-cache 边界.
它不定义新的 scoring,不替代各 workload manifest 或 [Workload Repair Ledger](WORKLOAD-REPAIRS.md).
旧 cache revision 已通过 MSI fresh-container 离线回归,不证明被缓存 GT 的内容正确.
085 的新 JS gold 修复单独记录于下文,不沿用旧通过记录;不是 Agent E2E.

## Audit Coverage

| Scope | Tasks | Verifier runtime retrieval |
| --- | ---: | --- |
| GAIA | 30 | 未发现 remote download |
| Terminal-Bench 2,除 `pytorch-model-cli` | 11 | 未发现 remote download |
| Terminal-Bench 2 `pytorch-model-cli` | 1 | 私有 MNIST test split,2 个 IDX,7,850,024 bytes |
| TUA-Bench private-cache revision | 11 | 29 个 active assets,40,659,398 bytes,均已核对 size/SHA256 |
| 其余 TUA-Bench | 7 | 未发现 remote download,含下述 `106` image/helper 检查 |

审计对象是实际调用的 Verifier entry point 及其可达 helper,不是按 `curl` 等字面出现次数计数.
QEMU Verifier 的 `localhost`/telnet 是 container 内 guest 交互,不是远程 dataset 下载.
Image build 或原 reference 中的 pip/apt,保留的 upstream bootstrap,以及 Agent 的任务检索
属于其他阶段.因此本结论不表示所有 image builds,reference solutions 或 tasks 完全离线.
本次不改变 `task.yaml` 的 network policy.回归 harness 主动断网,正式运行仍使用原 container
网络配置;无 Verifier download 依赖不等于强制 network isolation.

TUA `106` 的实际 image 为
`sha256:a9d62a4072d42fd59c0740e382a81b356c5050dd7193d840cba95df1dece4ea8`.
独立 `--rm --read-only --network none` container 中读取的
`/app/.osworld/check_password.sh` SHA256 为
`fc645b23f28b3d30fd7bd0df67a8afd7b340b3a8a2d3813955dd154e91f0a97c`.
该 helper 使用 `expect` 与本地 `su`/login password 交互,未发现 remote retrieval;临时
container 已移除.这只是 image/helper 审计,不是该 task 的新 oracle 或 Agent E2E 结果.

## Private Boundary

- Assets 只放在 workload 的 private `tests/`,由 Runner 在 Agent 完全结束后晚注入.
  不得 COPY 到 workload image,公开 tool directory 或提前挂载给 Agent.
- TUA `tua-private-verifier-assets-v1` 仅替换原 fetch 路径,固定 GT bytes,原 comparison,
  instruction 和 reference 不变.原 exact URL 的来源固定与 manifest Schema 见
  Asset Preparation (Effbench source: `research/workload_panel/verifier_assets/README.md`).
- `079` 保留原 missing-input 恢复和 metadata-only scoring,恢复来源沿用已批准的同一黄安音频.
  本次缓存不引入音频完整性评分,也不把曾含 HTML 的 upstream blob 声称为恢复后的音频来源.
- `085` 的后续 `tua085-js-gold-v1` 修复两个误存为 Drive warning HTML 的 JS gold,
  manifest 标注原 Drive 来源,不改比较规则.Reference 仅改 fetch,四份模板独立保存在
  `solution/assets/`,不联网或读取 private tests.该目录也不得注入正式 Agent.
  新验证见 [JS Gold Evidence](../tasks/agtasks/tua-085-webext-happy-scaffold/evidence/js-gold-v1/README.md).
- CLI `private-mnist-test-v1` 仅使用原 MNIST test split,不缓存 train split,不改 expected
  predictions,threshold,transform 或样本顺序.原 `/app/data` 与 Agent 输入不变,Verifier
  使用私有路径及 `download=False`,详见 [Private MNIST Assets](../tasks/agtasks/tb2-pytorch-model-cli/tests/assets/README.md).
- 缺失/损坏或不可信 cache 必须在评分前非零退出且不写 reward.它属于 Verifier infrastructure
  failure,不是 task `reward=0`;入口会清除 reserved stale reward,没有 live download fallback.

## Preparation And Validation

TUA preparation 的网络权限,固定来源,命令和 public entry points 统一见
Asset Preparation (Effbench source: `research/workload_panel/verifier_assets/README.md`);MNIST 来源与检查命令见
[Private MNIST Assets](../tasks/agtasks/tb2-pytorch-model-cli/tests/assets/README.md).
运行前须执行各 selected workload 的实际 preflight,不能只信任 `ready` 或 manifest hash.
重复准备只能复核可信缓存,不得静默换源或把坏 cache 当作负例评分.

原 scoring/immutable reference 和 fail-closed 边界由
[TUA Unit Tests](../tests/unit/tasks/tua_verifier_assets/README.md) 与
[MNIST Unit Tests](../tests/unit/tasks/terminal_bench_verifier_assets/README.md) 检查.
Unit Tests 和上述 asset/image audit 不替代新 image 的离线正反例与三轮原 reference→Verifier
回归.Reference 所需依赖由专用 harness 单独准备,不得在 reference 前暴露同一 container 的
private tests.结果与 readiness 以逐题新 evidence 为准,未完成回归的 revision 保持 `staged/0`.

本轮 MSI 回归:11 个 TUA 共 33/33 reference reward=1,11/11 baseline reward=0,
22/22 缺失/损坏缓存非零退出且无 reward.CLI 三个 fresh reference 均原 6/6 tests 通过,
错误 CLI output 被判 reward=0,缺失/损坏私有 MNIST 均报 infrastructure error 且无 reward.
TUA `079/110` 是输入编辑 reference,其余九题为 `gold_acceptance`;CLI 原 reference 实际生成程序.
逐题 evidence 保存于 `evidence/verifier-cache-20260909/`.TUA 原始日志在 MSI/AOC 的
`results/verifier-cache-20260909/tua/`;CLI 完整日志仅保留 MSI 的 `tb-cli/a0e2ls/`,
AOC 保留其精炼 evidence.全部临时回归容器已清理,旧实验 rewards 不变.
`079` 还在独立离线 container 调用原 `ensure_downloads()`,15 个 inputs 全部恢复并匹配
缓存 hash,再次调用不改写文件.见 Recovery Boundary (Effbench source: `results/verifier-cache-20260909/tua079-recovery/README.md`).

本 cache revision 与旧 `v1` matrix 属于不同 workload revision.必须保存 source/assets hashes,
实际 image IDs 和新回归证据,不得覆盖历史 cohort,回填旧 reward 或沿用旧 readiness 证明新 cache.
