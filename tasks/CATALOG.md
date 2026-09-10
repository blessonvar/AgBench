# Formal Workload Panel

本 catalog 对应从 AOC 更新的 AgBench 60-task formal panel.正式任务位于
`tasks/agtasks/<task-id>/`,开发任务保留在 `tasks/tests/`.论文分类见 [AgTasks](agtasks/README.md).

| Source | Count | Share | Current state |
| --- | ---: | ---: | --- |
| GAIA | 30 | 50% | 30 ready |
| TUA-Bench | 18 | 30% | 18 ready |
| Terminal-Bench 2 | 12 | 20% | 12 ready |
| Total | 60 | 100% | 60 ready |

`State` 对应当前 `import-manifest.json`.`staged` 表示当前修订尚未完成必要验证;旧 revision 的
3 次 oracle records 不会自动转移.先前 11 项环境/input/instruction 修订已在 MSI 完成检查与
三轮 reference→Verifier;随后 11 个 TUA 和 CLI 私有 Verifier cache 另通过三轮离线正反例回归.
本次 cache 只更新 Host private tests,不改变 workload image.`ready` 表示环境与评分链路可运行;固定答案或
gold 产物验收不等于真实求解,也不保证指定 Agent 成功.具体 validation kind 和 evidence 见
[Workload Repair Ledger](../docs/WORKLOAD-REPAIRS.md)及各 workload README.

使用 live web 的 attempt 必须记录 timestamp,其 source state 不等价于 frozen snapshot.
World Bank 和 USGS 按用户决定保持 upstream 题面和 GT,不表示 live-data/GT 冲突已解决.
PDB 和 Prize boxes 保留已批准的 GT `1.46` 和 `12000`.TUA `116` 保留原 reference/Verifier,
`079` 只修复输入,不改变 metadata-only 评分.这些保留项不应被描述为 contract 已全面核查.
TUA gold 与 CLI MNIST 的已识别 Verifier 下载依赖已固定为私有缓存,缺坏 cache 报
infrastructure error,不记为 task reward=0.旧 010 TLS failure 及联网回归只属历史 evidence.
完整审计和新验证边界见 [Private Verifier Assets Audit](../docs/VERIFIER-ASSETS.md).
本轮没有恢复正式实验或重写历史 reward.
TUA `085` 的两份 JS GT 已修复 Drive warning HTML 污染,比较规则不变;
新 `tua085-js-gold-v1` 已通过 MSI 独立三轮离线 gold acceptance 与负例,不沿用旧通过记录.

## GAIA

| Workload | Level | Type | Network | Task | State |
| --- | ---: | --- | --- | --- | --- |
| `1f975693-876d-457b-a649-393859e79bf3` | 1 | `local_file` | `none` | 从 MP3 提取指定 page numbers. | ready |
| `389793a7-ca17-4e82-81cb-2b3a2391b4b9` | 1 | `local_file` | `none` | 从 road layout text 计算最少 cell towers. | ready |
| `5cfb274c-0207-4aa7-9575-6ac0bd95d9b2` | 1 | `local_file` | `none` | 分析 spreadsheet 中 colored cells 的闭合路径. | ready |
| `65afbc8a-89ca-4ad5-8d62-355bb401f61d` | 1 | `local_file` | `none` | 沿 Excel map 路径读取目标 cell color. | ready |
| `7bd855d8-463d-4ed5-93ca-5fe35145f733` | 1 | `local_file` | `none` | 汇总 spreadsheet 中 food sales. | ready |
| `a3fbeb63-0e8c-4a11-bff6-0e3b484c3e9c` | 1 | `local_file` | `none` | 统计 PowerPoint 中提到 crustaceans 的 slides. | ready |
| `cffe0e32-c9a6-4c52-9877-78ceb4aaa9fb` | 1 | `local_file` | `none` | 从 DOCX Secret Santa records 推断缺席 giver. | ready |
| `076c8171-9b3b-49b9-a477-244d2a532826` | 2 | `local_file` | `none` | 计算 spreadsheet vendor revenue-to-rent ratio. | ready |
| `6359a0b1-8f7b-499b-9336-840f9ab90688` | 2 | `local_file` | `none` | 从 diagram 计算 polygon area. | ready |
| `7dd30055-0198-452e-8c25-f73dbe27dcb8` | 2 | `local_file` | `none` | 解析 PDB 并计算 atom distance. | ready |
| `bfcd99e1-0690-4b53-a85c-0174a8629083` | 2 | `local_file` | `none` | 联合分析 ZIP 中 PDF 和 applicant records. | ready |
| `9b54f9d9-35ee-4a14-b62f-d130ea00317f` | 3 | `local_file` | `none` | 关联 ZIP 中 XML 和 spreadsheet records. | ready |
| `27d5d136-8563-469e-92bf-fd103c28b57c` | 1 | `calculation` | `none` | 判断 proposition equivalence. | ready |
| `42576abe-0deb-4869-8c63-225c2d75a95a` | 1 | `calculation` | `none` | 按给定 grammar 完成 translation. | ready |
| `50ad0280-0819-4bd9-b275-5de32d3b5bcb` | 1 | `calculation` | `none` | 从 fixed text grid 提取 sentence. | ready |
| `6f37996b-2ac7-44b0-8e68-6d28256631b4` | 1 | `calculation` | `none` | 检查 finite operation table 的 commutativity. | ready |
| `e142056d-56ab-4352-b091-b56054bd1359` | 1 | `calculation` | `none` | 求 prize-box game 的 maximin strategy. | ready |
| `0bb3b44a-ede5-4db5-a520-4e844b0079c5` | 2 | `calculation` | `none` | 转换 Babylonian numeral. | ready |
| `14569e28-c88c-43e4-8c32-097d35b9a67d` | 2 | `calculation` | `none` | 修复并执行 Unlambda expression. | ready |
| `56db2318-640f-477a-a82f-bc93ad13e882` | 3 | `calculation` | `none` | 搜索 checksum weight 和 transposed columns. | ready |
| `11af4e1a-5f45-467d-9aeb-46f4bb0bf034` | 1 | `information_retrieval` | `bridge` | 检索 BERT 和 Transformer papers 并比较 encoder layers. | ready |
| `cf106601-ab4f-4af9-b045-5295fe67b37d` | 1 | `information_retrieval` | `bridge` | 检索 Olympics records 并找出最小 delegation. | ready |
| `d0633230-7067-47a9-9dbf-ee11e0a2cdd6` | 1 | `information_retrieval` | `bridge` | 检索 scikit-learn changelog. | ready |
| `0a3cd321-3e76-4622-911b-0fda2e5d6b1a` | 2 | `information_retrieval` | `bridge` | 查询 World Bank gross-savings data. | ready |
| `48eb8242-1099-4c26-95d4-ef22b002457a` | 2 | `information_retrieval` | `bridge` | 查询 USGS nonindigenous species data. | ready |
| `9f41b083-683e-4dcf-9185-ccfeaa88fa45` | 2 | `information_retrieval` | `bridge` | 检索 IPCC report. | ready |
| `a7feb290-76bb-4cb7-8800-7edaf7954f2f` | 2 | `information_retrieval` | `bridge` | 分析 arXiv January 2020 listing. | ready |
| `05407167-39ec-4d3a-a234-73a9120c325d` | 2 | `information_retrieval` | `bridge` | 检索 Replit VSCode blog artifact. | ready |
| `42d4198c-5895-4f0a-b0c0-424a66465d83` | 2 | `information_retrieval` | `bridge` | 统计 Wikipedia revision history. | ready |
| `0bdb7c40-671d-4ad1-9ce3-986b159c0ddc` | 3 | `information_retrieval` | `bridge` | 关联 NASA image 和 astronaut records. | ready |

GAIA distribution:Level 1 = 15,Level 2 = 12,Level 3 = 3;local-file = 12,information retrieval = 10,calculation/tool-use = 8.

## TUA-Bench

| Workload | Type | Network | Task | State |
| --- | --- | --- | --- | --- |
| `010-pivot-product-revenue` | `office_productivity` | `bridge` | 计算 revenue 并创建 product Pivot Table. | ready |
| `017-clean-movie-titles` | `office_productivity` | `bridge` | 清理 spreadsheet movie titles. | ready |
| `022-monthly-sales-line-chart` | `office_productivity` | `bridge` | 汇总 monthly sales 并创建 line chart. | ready |
| `026-sales-cogs-column-chart` | `office_productivity` | `bridge` | 创建 Sales 和 COGS clustered column chart. | ready |
| `059-make-summary-slide` | `office_productivity` | `bridge` | 在 presentation 中创建 Summary Slide. | ready |
| `061-insert-features-table` | `office_productivity` | `bridge` | 在 Features slide 插入 5x2 table. | ready |
| `116-bottom-left-page-numbers` | `office_productivity` | `bridge` | 为 document 添加 bottom-left page numbers. | ready |
| `117-comma-text-to-table` | `office_productivity` | `bridge` | 将 comma-separated text 转换为 Writer table. | ready |
| `049-remove-dog-background` | `multimedia_design` | `bridge` | 移除 image background 并导出 transparent PNG. | ready |
| `053-make-palette-png` | `multimedia_design` | `bridge` | 转换为 palette-based PNG 并保持 visual appearance. | ready |
| `079-fix-mp3-metadata` | `multimedia_design` | `bridge` | 按 filenames 修复 MP3 metadata. | ready |
| `110-rotate-macintosh-video` | `multimedia_design` | `bridge` | 旋转 video 并保存 corrected result. | ready |
| `000-count-nuclei` | `scientific_engineering` | `bridge` | 对 microscopy images 进行 nuclei counting. | ready |
| `004-place-heater-for-sensors` | `scientific_engineering` | `bridge` | 用 OpenFOAM 反求 heater position. | ready |
| `050-mri-png-slices` | `scientific_engineering` | `bridge` | 将 axial MRI slices 导出为 PNG. | ready |
| `084-plate-thermal-sim` | `scientific_engineering` | `bridge` | 运行 OpenFOAM heated-plate simulation. | ready |
| `085-webext-happy-scaffold` | `system_software` | `bridge` | 创建 unpacked browser extension scaffold. | ready |
| `106-create-charles-ssh-user` | `system_software` | `bridge` | 创建具有指定 home 和 password 的 local user. | ready |

TUA-Bench distribution:Office & Productivity = 8,Multimedia & Design = 4,Scientific & Engineering = 4,System & Software Operations = 2.

## Terminal-Bench 2

| Workload | Resource profile | Network | Task | State |
| --- | --- | --- | --- | --- |
| `llm-inference-batching-scheduler` | `CPU-heavy` | `none` | 生成满足 constraints 的 optimized LLM batching plans. | ready |
| `pytorch-model-recovery` | `CPU-heavy` | `none` | 恢复 PyTorch architecture 并导出 TorchScript model. | ready |
| `password-recovery` | `CPU-heavy` | `none` | 从 deleted filesystem data 恢复 password. | ready |
| `sam-cell-seg` | `I/O-heavy` | `bridge` | 从 cell rectangles 生成 polygon masks. | ready |
| `custom-memory-heap-crash` | `I/O-heavy` | `none` | 修复 optimized C++ heap crash 和 memory leak. | ready |
| `winning-avg-corewars` | `I/O-heavy` | `none` | 编写达到 win-rate thresholds 的 CoreWars warrior. | ready |
| `qemu-startup` | `memory-heavy` | `none` | 启动 QEMU guest 并暴露 telnet console. | ready |
| `sqlite-with-gcov` | `memory-heavy` | `bridge` | 构建启用 gcov 的 SQLite. | ready |
| `distribution-search` | `memory-heavy` | `none` | 搜索满足双向 KL divergence 的 distribution. | ready |
| `pytorch-model-cli` | `mixed/long-horizon` | `none` | 构建 MNIST standalone inference CLI. | ready |
| `raman-fitting` | `mixed/long-horizon` | `none` | 拟合 graphene Raman spectrum peaks. | ready |
| `sanitize-git-repo` | `mixed/long-horizon` | `bridge` | 清理 Git repository 中的 API keys. | ready |

Terminal-Bench 2 的 classification 来自 reference solution 的 3 次 container-level resource measurements.完整 evidence 位于 `research/terminal_bench_2_selection/`.

上述三个 `bridge` workloads 允许 runtime 安装依赖.Raman 的 `raman-offline-numpy-scipy-v1`
预装固定 NumPy/SciPy 后禁用 runtime 网络,新 image 已通过三轮离线 reference 回归及三个 unsolved baselines,不继承旧联网证据.最新 SAM instruction revision 已通过 MSI
三轮 reference/demo→Verifier,每轮 9/9 tests;旧配置与新配置的 attempt 不应混为同一 revision.
SQLite 与 Sanitize Git 的既有验证记录见各 task README,本轮未再次运行.
Raman 旧联网 revision 的 Flash E2E 虽 raw reward=1,但访问了公开 reference/tests,不可计作独立求解成功;
原始结果不变,详见 Leakage Evidence (Effbench source: `results/repair-e2e-20260909-r1/raman-leakage.md`).

## AgBench Import Boundary

本次从 AOC working tree 导入全部 60 个任务,来源 commit 和逐文件 SHA-256 见
[aoc-import.json](agtasks/aoc-import.json).未把旧 AgBench `staged` 状态直接改成 `ready`,
而是导入已完成 AOC source 验证的 task revisions,包括 private assets 和实际 evidence.

`ready` 属于导入的 source revision,不表示所有 `agbench/*` images 已重新完成 container 回归.
当前部署 revision 为 `architecture-mcp-v1`:适配 image namespace/Dockerfile 名称,将 task 声明升级为
Schema 2 的显式 `workspace`,删除 task `tools`/node `mcp` 及重复的 MCP 源码和 image build stage.
原 Node.js 可用能力通过独立 Node image COPY 保留;Verifier 和其他 task dependencies 不变.
题面,Verifier,reference,私有缓存和历史 evidence 保持来源原文.移除文件的 source hashes 单独登记为
`removed_files`,修改的部署文件保留 source text 与前后 hashes,不做全局 Effbench-to-AgBench 文本替换.
历史 manifests/evidence 中的 source image tags 和 generated-file hashes 不改写;打包差异另记在 import record.
运行更新后的正式 suite 前需用当前路径重建 task images,不使用旧 `agbench/*` image 作为新修订证据.
