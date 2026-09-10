# Agent Organization Contracts

`test_organizations.py` 使用真实 Runner loader 检查四个正式 YAML 的 model placement,独立 extension,
独立 MCP package/image,七个 task tools 与 LC 内部 publisher inventory,无累计 token 阈值,协作 deadline,CL 持续 Executor 与 LC Specialist 入口,LC 无次数上限与旧 worker limits 移除,credential inheritance 和按统一 runtime Docker COPY 布局可加载的 extension/prompt paths,以及四个 architecture 目录和 LL 入口移除.
Single declarations 不加载额外 budget extension,与运行实验使用同一 Runner timeout boundary.
不访问模型或 Docker.

```bash
runner/.venv/bin/python -m pytest -q tests/contract/agents
```

`test_panel.py` 验证正式 60-task panel 的路径闭合,自定义 source 和重复任务拒绝.
