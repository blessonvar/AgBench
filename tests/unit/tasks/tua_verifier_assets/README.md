# TUA Private Verifier Asset Tests

- `test_assets.py`:已导入 task helper 的缓存校验,缺坏缓存 fail-closed,评分 AST 与 instruction/reference boundary.
- `test_readiness.py`:原 AOC source revision 的离线正反例与三轮 reference evidence,原 image identity 单独校验.
- `test_webext_repair.py`:获批 JS gold bytes,原比较规则与离线 reference 执行.
- `baseline.json`:来自 Effbench 的修订前固定 baseline,不按当前文件重算.

路径适配仅将源码 task 引用指向 AgTasks.测试不调用模型或 Docker,不引入 research preparation code.

Task fixtures 使用 `tasks/agtasks/` 的稳定 ID.原声明/Dockerfile 的 evidence 通过导入记录中的原文校验,适配后的打包文件另有严格差异检查.
