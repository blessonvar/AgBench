# JS Gold Repair Evidence

2026-09-09 用户批准 `tua085-js-gold-v1`.这不是模板规则放宽,而是修复两份下载污染的 GT.

| File | Bytes | SHA256 |
| --- | ---: | --- |
| `background_script.js` | 77 | `44422f65906887e4f7f726bf2308afaefddc9c8f46f5044cf584d2f615467871` |
| `browserAction/script.js` | 57 | `8d579f0799f3083f291d85dba02399b3458d59085bd2a19aced516becbb62d18` |

原件经 Google Drive 公开下载确认取回,与 `webext.eu/assets/bg.js` 和
`webext.eu/assets/popup/script.js` 逐 byte 一致.没有从 Agent 输出构造 GT.
`provenance.json` 固定原 file IDs,UTC,size/hash,官方模板对照与旧 HF warning hash.
恢复后的原件包含在 `solution/assets/` 和 private `tests/assets/`,不依赖外部 evidence 目录.
服务器 Last-Modified 只是声明,不构成历史不可变保证.

## Validation

Status: `passed`.2026-09-09 17:44:09–17:45:13 UTC 在 MSI 完成三轮离线 reference→Verifier,
均 reward=1;另一个 fresh baseline=0.两个旧 warning 输出分别为0,缺失/损坏缓存均 exit=2
且无 reward,每组负例恢复后均为1.四个 containers 均 `network=none,2 CPU,4 GiB`,
reference 前后 `/tests` 不存在,随后才注入 private tests;全部清理,无 OOM.

Image: `sha256:987ebe80d5d516f32924b6dee759217cb66ce914d361fdee49e99a63dc8e9a91`,未 rebuild.
[task-result.json](validation/task-result.json) 记录39项 source hashes 和321项日志 hashes;
[validation/](validation/) 包含完整命令,stdout/stderr,Verifier logs 及 cleanup confirmations.
归档与 MSI 原始 task-result SHA256 均为
`ec4d003b0f21b7629151a8d69be90ac1eaad6faac2ed89af50184855e89f2a96`.
记录内的绝对路径仅是历史执行位置,评分和阅读本归档不依赖该外部目录.

通过只代表 `gold_acceptance`,不是实际网站操作或 Agent E2E.MSI 正式 workload 未覆盖;
旧 `evidence/verifier-cache-20260909/` 与历史 experiment 不修改.
