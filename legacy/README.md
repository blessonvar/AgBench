# Legacy Architectures

正式入口为 `agents/sl`,`agents/sc`,`agents/cl`,`agents/lc`.LC 固定采用 `review-v7`:
按需咨询,输出截断或显式检查失败后的强制 review,同一 task 的 Cloud history,
以及 review/native compaction 重叠.任务结束不要求 Cloud approval.

## Archive Boundary

此目录在各设备本地保存过时源码快照与运行控制配置,不参与 pnpm workspace,image build 或正式 panel.
除本说明外,归档内容不纳入 Git 或 Docker build context.旧结果保留原 policy 和 image identity,
不得作为当前 LC 的正式结果.实验 traces 和 outputs 保留在原 results/run 目录.

## Inspect An Archive

```bash
tar -tzf legacy/lc-on-demand-1307afe.tar.gz
```

AOC 的 `lc-on-demand-1307afe.tar.gz` 保存更新前的 LC 源码和共享 runtime;
`lc-review-v6.tar.gz` 保存带最终 review gate 的开发快照.本地 `state/` 保存已停用的控制配置,
`manifest.json` 记录归档来源和 hashes.这些快照仅供追溯,不作为可直接启动的 architecture.
