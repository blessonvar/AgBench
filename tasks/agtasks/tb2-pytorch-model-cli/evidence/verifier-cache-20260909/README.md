# Private MNIST Cache Validation

`task-result.json` 记录 MSI 的新 revision 验证摘要和 source/image hashes.
三轮 fresh original reference 均在 `/tests` 不存在时执行,之后断开外网才注入 private tests;
每轮原 6 个 Tests 全过,且私有 loader 的 10000 张图像和 labels 与原 image cache 完全相同.
独立 negative control 为 reward=0,missing/corrupt cache 为 exit=2 且无 reward.
六个临时 validation containers 均已移除,原 image 和其他 services 未修改.

原始 commands/logs 仅保留在 JSON 指向的 MSI directory. `previous_task_backup` 是部署前的
旧 task 备份,不会删除历史 evidence. 这里不包含 Agent traces 或完整产物.
