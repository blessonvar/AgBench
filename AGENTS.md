# AgBench Agent 指南

## 阅读顺序

1. 先阅读根目录 `README.md` 和与请求直接相关的 Tests,代码及研究文档.

## Language Rules

- 仓库文档,Task,Issue 和 PR 中的 titles,headings,field labels,proper nouns,professional terms,
  commands,code symbols,file paths,YAML keys,IDs,statuses 和 enum values 保留英文及其原始拼写.
- 面向维护者的文档叙述使用中文,保留上述英文术语和标识.
- 项目代码及配置中的 comments,docstrings,日志,错误信息,tool descriptions 和 Agent prompts
  全部使用英文.`agents/*/prompts/*.md` 中的运行时 prompt 也遵守此规则,README 除外.
- Tests 的说明和普通 fixture 叙述使用英文;有语义要求的 Unicode fixture 可使用 escapes 保留原值.
  导入的 benchmark 题面,数据,Verifier 和 reference 保留原始内容,不得因语言整理改变实验语义.
- 中文和英文混排时统一使用 ASCII punctuation,不使用全角或中文 punctuation.

## Engineering Rules

- 文档和代码实现必须精炼.每一句文档和每一段代码都应承担不可省略的职责;避免过度设计,保持
  implementation 简洁,易读且边界干净.
- 为具有稳定职责,public boundary 或较高理解成本的 module 维护 `README.md`.README 必须提供
  足够的 `Quick Start` 和 public entry points 说明,并说明 module purpose,responsibility boundary,
  key invariants,dependency constraints,以及相关 design document 和 Schema 的位置.
  `Quick Start` 应提供可直接执行或可最小化改写的基本用法;public entry points 应说明导入路径和
  各入口的职责.README 不得复制可从代码或规范获得的完整定义.修改 module 后,Agent
  必须检查其 README,仅当上述信息变化时同步更新.简单目录,纯内部实现目录和
  generated directory 不强制创建 README.
- public API 必须通过语言原生 documentation comments 说明 purpose,parameters,return value,
  errors,constraints 和必要 example;Python 使用 docstring.public symbol 的文档只定义符号级使用方式,
  不得取代或复制 module README 和 Schema 中的语义定义.为具有稳定职责或非显然 invariant
  的非 public module,class 或 function 添加简洁 docstring;简单 internal helper 无需强制添加.comment 和
  docstring 只解释 purpose,responsibility 或 why,不得复述 implementation,全文使用英文.
- 每次新增或修改 Test 时,对应 test directory 必须包含 `README.md`,并简要说明该目录中每个
  test file 或 fixture 验证的 behavior 或 boundary.
- Runtime implementation Tests 必须集中在 `tests/` tree.纯 Unit Tests 位于镜像 runtime package 的
  `tests/unit/agbench/<module>/`;仅在存在真实边界时使用 `tests/integration/`,`tests/acceptance/`,
  `tests/contract/` 或 `tests/e2e/`.Harbor-compatible workload Verifier 必须保留在对应
  `tasks/<org>/<task>/tests/`,并通过 `tests/test.sh` 或 `tests/test.bat` 暴露 Harbor protocol.
  `src/agbench/` 只包含 runtime code.

## 交付规则

- 修改前检查相关代码,Tests,README 和 Schema,保持 observable behavior 与 public boundary 一致.
- 不得为了让实现通过而削弱 evaluator 或 Verifier;发现冲突时必须报告.
- Handoff 前运行与改动风险相称的 validation,并报告精确 evidence 和尚未解决的决策.
- 未经用户明确要求,不得 commit,merge,release 或产生 production effects.
