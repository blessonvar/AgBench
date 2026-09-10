# Workload Repair Ledger

2026-09-08 根据 MSI r3 traces 核查后的修订边界.历史 events,reward 和 oracle records 保持不变.
本文件记录批准范围,不替代各 workload manifest,image ID 和 validation evidence.
后续用户确认:已证实的问题PDB/Prize保留Effbench修正;World Bank/USGS及未定GT争议
沿用upstream.保留原reference,分别记录环境检查和答案/产物验收,不强制改成自动求解程序.

## Engineering Changes

- MCP:显式 execution timeout 和 cancellation;typed image 不再序列化为文字.
  text-only model收到未交付提示,未隐式增加OCR/ASR或更换主模型.
- Runner:在cleanup前有界导出`/logs/artifacts`,记录Verifier phase和hash;采集失败不改变判分.
  这不是验证前的Agent filesystem snapshot,尚未由Verifier保存的文件不在此承诺内.
- TUA `010/026/061/085`:增加private diagnostics和产物保存,不放宽原比较条件.
- GAIA:补普通文件解析/decoder dependencies,新增input preflight及真实reference.
- GAIA Audio:经确认新增workload-local CPU ASR,固定engine/weights/线程配置,不提前提供transcript.
- TUA `079`:修复同一原始音频的下载污染,固定assets并在build验证音频;不修改评分标准.
- Private Verifier cache:11 个 TUA 的 29 个 assets 和 CLI MNIST test split 固定在私有 tests,
  仅替换检索层;缺失/损坏先报 infrastructure error,不生成 task reward=0.

实现入口见[MCP Adapter](../runtime/pi/mcp-adapter/README.md),[Runner](../runner/README.md),
各 workload 的 README,`import-manifest.json`和环境asset manifests.
Local Revisions (Effbench source: `research/workload_panel/local-revisions.json`)固定可重放的源码hash,
fresh import必须匹配原始source digest,且不能继承旧revision的ready状态.
SAM的instruction修订由Terminal-Bench Importer (Effbench source: `research/terminal_bench_2_selection/README.md`)
按固定upstream instruction hash重放,原文保存在`instruction.upstream.md`.

## Decisions

| Item | Status | Approved boundary or pending choice |
| --- | --- | --- |
| PDB `7dd30055` | approved | 用户再次确认保留Effbench修正GT1.46,按nearest picometer题意与真实Bio.PDB计算 |
| Prize `e142056d` | approved | 用户再次确认保留空盒说明和Effbench修正GT12000,使用真实穷举 |
| World Bank `0a3cd321` | keep_upstream | 用户决定保留原题和GT,不自行冻结数据或改答案;live冲突仅记录为限制 |
| USGS `48eb8242` | keep_upstream | 用户决定保留原题和GT,不修改计数口径;records/individuals争议仅记录为限制 |
| Audio `1f975693` | approved | 预装固定CPU ASR及权重,Agent自行调用,runtime离线并限制线程;不预转录,不改题面或GT |
| Polygon `6359a0b1` | pillow_only | 用户决定仅保留Pillow,不增加OCR或vision模型,GT39不变;decoder通过不等于可解 |
| Applicants `bfcd99e1` | approved | 解析PDF与XLSX的真实reference;GT17,题面,network:none和Verifier不变 |
| TUA `079` | input_repair_only | 同一音频恢复与build校验已获准;暂缓评分修订,保留补缺失input和metadata-only逻辑,补齐来源改为私有缓存 |
| TUA `116` | deferred | 用户决定先搁置;reference与Verifier不改,旧固定数字footer验证不证明满足原题 |
| TUA `010/026/061` | evidence_first | 仅诊断;语义等价输出如何判分须先看diff再确认 |
| TUA `085` | js_gold_repair | 原 Drive 两份 JS 核对后用户批准修复 GT,reference 同步离线固定来源;只改变污染的 expected bytes,不改比较规则 |
| SAM | approved | 明确四个required named flags及output_path为CSV文件,新instruction revision;hidden tests,算法要求与历史结果不改 |
| Raman | offline_dependencies | 2026-09-09 批准预装 NumPy2.3.1/SciPy1.16.0,关闭 runtime 网络;新 image 独立验证,旧联网答案污染结果保留 |

## Validation Boundary

- `answer_acceptance`/`gold_acceptance`:固定答案或gold产物可被Verifier接受,不证明真实操作路径.
- `input_preflight`:hash,格式,普通依赖和可解析性检查,不证明task-solving success.
- `solution_path`:reference从公开输入实际计算/编辑,在同一新image上执行,不得读取private GT.
- 活跃修订在完成对应验证前保持`staged`;旧3次oracle通过记录只属于旧revision.
  source Effbench 的 readiness gate 保持不变,不会自动跳过或放行这些tasks.
- 当前修订的readiness回归包含image/input检查、正反例和3次fresh-container原reference→Verifier.
  固定答案与gold复制仅记录为`answer_acceptance`/`gold_acceptance`,不是实际求解或Agent能力证据.
  音频decoder通过不等于ASR,图像解码通过不等于模型已看懂图.不改Verifier或把旧通过次数移植过来.
- Audio/Polygon已另做实际输入诊断,推导答案通过原Verifier;保留原reference即可回归评分链路.
  当前的`ready`定义为环境与验证链路可运行,不要求指定Agent成功,不保证live数据始终不变.
- 修改后的instruction/GT/输入/image属于新revision,必须重新运行;不回填旧reward或混入旧矩阵.

## Previous Validation Evidence

2026-09-08 至 2026-09-09 在 MSI 并行部署并回归本轮 11 项修订.最终每题三个 fresh containers
共 33/33 reference→Verifier 通过,旧 image/source 已备份.缓存修订前正式 panel 为 60 ready,0 staged;
其中其余 49 项沿用既有验证,并非当轮重测.失败的初始 harness/network 记录保留,不计作成功.
下表只属于缓存修订前的 evidence;当前状态以各 manifest 和后续 Offline Cache Validation 为准.

| Scope | Evidence | Limit |
| --- | --- | --- |
| GAIA Applicants/PDB/Prize | 完整 active image 构建,每题 3/3 `solution_path` reward=1,错误答案均 reward=0 | private tests 在 reference 后注入;PDB=1.46,Prize=12000;不是 Agent E2E |
| GAIA Polygon | 完整 image 构建,input preflight 及 3/3 原 reference `answer_acceptance` 通过,错误答案均拒绝 | 已 ready;无 OCR/vision,固定答案 reference 不是自动几何求解 |
| GAIA Audio CPU ASR | 完整 image 构建,新回归离线 ASR 及 3/3 原 reference `answer_acceptance` 通过,错误答案均拒绝 | 已 ready;ASR 和固定答案验收分别记录,不混称自动求解;[ASR evidence](../tasks/agtasks/gaia-1f975693-876d-457b-a649-393859e79bf3/evidence/asr-validation-20260908/README.md) |
| SAM instruction | 完整 active image 构建,3/3 原 reference/demo→Verifier,每轮 9/9 tests;独立缺失 solution 负例 reward=0 | 已 ready;原 reference/hidden tests 未改,CPU-only;[Evidence](../tasks/agtasks/tb2-sam-cell-seg/evidence/readiness-20260908-lpas0y/README.md) |
| MCP adapter | `tsc --noEmit`通过,4个Test files通过 | 使用mock边界验证timeout,cancellation和typed content,未调用付费模型 |
| Runner artifact export | 18个Unit Tests通过,真实Docker shared-Verifier Integration Test通过 | 独立测试container已清理,未部署长期Agent service |
| TUA `010/026/061/085` diagnostics | 每题 cached build/input preflight,未求解 baseline=0 及最终 3/3 `gold_acceptance`;AOC/MSI 各 101 Unit Tests 通过 | 已 ready;保留原 scoring,仍需 live Hugging Face gold.010 首批一次 TLS exit 35 后另起三轮全部通过,失败未删 |
| TUA `079` input repair | 完整 active image 构建,3/3 原 reference 编辑→Verifier 通过;每轮 blank tags=0,五首 decoded PCM 前后相同 | 已 ready;仍是旧 metadata-only Verifier,PCM 检查不是新增评分;[Deployment evidence](../tasks/agtasks/tua-079-fix-mp3-metadata/evidence/deployment-20260908-eiib2j/README.md) |
| Targeted Python regression | 293 passed,含最终 revision hash/readiness evidence 检查 | 范围为 Runner 非 resources Unit Tests,两个 importer 及 TUA diagnostics/ASR;不是全仓库 pytest |
| MSI deployment regression | 同步配套 importer 后 157 passed | 范围为 importer/readiness/TUA diagnostics;未启动正式 experiment |
| GAIA parser/reference Host Tests | 专用Python 3.11环境35 passed,1 skipped | AOC缺ffmpeg导致skip;MSI已另行完成真实decoder验证 |

GAIA 的最终 image/reference 证据见各 task 的 `evidence/readiness-20260908/`.
汇总及执行脚本位于本地和 MSI `results/readiness-deploy-20260908/`;各 task 内保留可追踪的精炼
evidence.不得用 decoder-only evidence 替代新增工具或整题 validation.实验尚未恢复,
现有 paused container,Agent/LLM services 及历史 artifacts 保持不变.

## Offline Cache Validation

2026-09-09 MSI 的 11 个 TUA cache revisions 已通过 33/33 fresh reference→离线 Verifier,
11/11 fresh unsolved baseline=0,22/22 缺失/损坏缓存负例非零退出且无 reward.四个独立
containers/题,reference 阶段无 private tests,随后断开 bridge 再注入 tests;无 OOM,全部清理.
`079/110` 是实际输入编辑 reference,其余是 `gold_acceptance`,不是 Agent E2E.
本轮只改 Host 私有 tests,workload image 未改.各题新证据位于
`evidence/verifier-cache-20260909/`,旧 records 不变.全部 60 题的检索边界与来源见
[Private Verifier Assets Audit](VERIFIER-ASSETS.md).CLI MNIST 同样通过 3/3 fresh reference,
每轮原 6/6 tests;错误 output=0,缺失/损坏 cache 非零退出且无 reward.三轮全部 10,000 个
私有样本与原 image 数据一致,仅检索路径变化;新 evidence 见该题
`evidence/verifier-cache-20260909/`.

最终 AOC/MSI targeted regression 均 467 passed,不是无参数 root pytest.两端正式 60-task queue
与 runtime/workload source 摘要一致,MSI 的 60 个 workload images 均存在,当时为 60 ready/0 staged.
候选 Agent image 实测 73 个 source files 与 Host 匹配,但尚未替换旧长期 service.
遗留 paused CL container 和旧 Agent service 清理待用户确认,正式 LC group 未启动.
详见 Deployment Verification (Effbench source: `results/msi-lc-c2-cache-control/deployment-verification.json`).

## Raman Network Revision

2026-09-09 `raman-runtime-network-v1` 将 workspace 从 `none` 改为 `bridge`,Importer 同步重放.
初次只改声明时为 `staged/0`,未改 image 或评分.随后在 MSI 当前 adapted image 的隔离副本完成
三轮 fresh reference→Verifier,每轮 3/3 assertions 通过,reward=1;unsolved baseline=0.
Reference 联网安装 NumPy2.3.1/SciPy1.16.0,结束后断网并 late-inject private tests;四容器均清理.
AOC 更新为 `ready/3`,完整 source snapshot 和日志自包含归档在
[Raman Network Evidence](../tasks/agtasks/tb2-raman-fitting/evidence/raman-runtime-network-v1/README.md).
MSI canonical 尚未覆盖;后续新 run 需使用已修复副本或先部署声明.
联网只解除依赖获取限制,不保证下载或拟合正确.历史 experiment reward 和 resource profiles 不变.
AOC targeted regression 为 43 passed,范围为 Terminal-Bench selection/importer 和 panel static Tests;
不含 Docker 构建或 oracle execution.
上述 43 passed 属于初次网络声明修订;新 evidence 归档后的相关 combined regression 为 344 passed.
随后 Flash Agent E2E raw reward=1,但 trace 显示 Agent 通过公网下载本题公开 reference/tests,
再按 reference 拟合并复制断言自检.此 attempt 不可计作独立 capability success;
`ready/3` 仅证明环境与 reference path 可运行,不代表公网答案泄漏边界已解决.
详见 Raman Leakage (Effbench source: `results/repair-e2e-20260909-r1/raman-leakage.md`),原始 reward 保持不变.

## Raman Offline Revision

用户批准 `raman-offline-numpy-scipy-v1`:系统 Python 预装 `numpy==2.3.1`,`scipy==1.16.0`,
workload 恢复 `network: none`,独立 image tag 为 `effbench/tb2-raman-fitting:offline-numpy-scipy-v1`.
不改 instruction,input,reference 或 Verifier.原 pip 安装语句保留,其固定版本由 image 满足.
Image 内 `/opt/effbench/raman-packages.json` 保存实际 wheels 来源和 hashes.
新 image 在 MSI 完成三轮 fresh offline reference→Verifier,每轮 3/3 assertions 通过,reward=1;
三个 fresh unsolved baselines 均为 0,六个 containers 全程 `none` 且收尾完成.
新 revision 已为 `ready/3`,不继承旧 image 的 oracle evidence;Importer 重放离线配置时仍为 `staged/0`.
完整证据见 [Offline Validation](../tasks/agtasks/tb2-raman-fitting/evidence/raman-offline-numpy-scipy-v1/README.md).
新运行与 validation 见 Offline E2E (Effbench source: `results/raman-offline-e2e-20260909-r1/README.md`).
该 revision 已部署 MSI canonical,旧 workload/importer 已备份.独立 Flash Agent E2E 完成,
reward=0,wall time 993.893086s;文件存在检查通过,两项峰参数检查失败,不是 Runner failure.
Trace 显示 Agent 直接拟合 raw x,峰标签及 gamma convention 与 reference 不同.
原题未明确横轴单位与拟合参数定义,此失败仍有 contract 歧义,不能只归因于模型能力.
NumPy/SciPy 正常可用;可选 Matplotlib 导入失败不阻断拟合,公网请求被 `none` 阻断.
新 source/raw artifacts 已拉回 AOC 并校验 hashes,测试 containers 已收尾.
AOC 本轮 targeted regression 为 346 passed,未改原评分或重写历史 reward.

## Web-extension Source Recovery

2026-09-09 从原 Google Drive file IDs 的公开下载确认流程取回两份 JS:
`background_script.js` 为 77 bytes,`browserAction/script.js` 为 57 bytes.二者与当前
`webext.eu` 官方模板及 SC attempt007 的已记录产物 SHA256 一致;原 pinned HF gold 则是
Drive warning HTML.这证明两个 JS comparison 的 GT 缓存污染,不等于已执行修正版完整评分.
只读恢复文件,UTC,headers,hashes 和来源链见
Recovery Audit (Effbench source: `results/tua085-drive-recovery-20260909/README.md`).
随后用户批准 `tua085-js-gold-v1`:两份恢复 JS 已作为 private GT,reference 的四份模板也独立
固定在 `solution/assets/`,不再下载旧 HTML.原 exact URL 只作为查找 key,实际来源写入 provenance.
只改变两个 expected files 与 reference fetch,原代码备份和旧 warning bytes 保留,
题面,image,comparisons 与历史 reward 不变.新 revision 已通过 MSI 三轮离线 gold acceptance=1,
baseline/两个旧 HTML 输出=0,缺失/损坏 cache exit=2 且无 reward,四容器均清理.
AOC 已更新 `ready/3`;MSI 本次只验证隔离副本,未覆盖正式 workload.回归见
[JS Gold Evidence](../tasks/agtasks/tua-085-webext-happy-scaffold/evidence/js-gold-v1/README.md).
随后 MSI 的 DeepSeek V4 Flash / thinking high 独立 Agent E2E 通过,reward=1,attempt wall time 261.768s.
Agent 实际驱动 webext.eu 生成 ZIP,两份 JS 与修复 GT 的 SHA-256 完全一致,5项检查全部通过.
原始 attempt 与命令见 Repair E2E (Effbench source: `results/repair-e2e-20260909-r1/README.md`),不回写旧实验 reward.

## AgBench Validation

本文保留 AOC task 修订决策与历史 evidence,不执行 Effbench research preparation 工具.
当前打包与逐文件来源映射见 [AOC Import](../tasks/agtasks/aoc-import.json).

```bash
runner/.venv/bin/python -m pytest -q tests/unit/tasks tests/contract/tasks
```
