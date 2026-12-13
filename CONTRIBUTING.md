# 协作约定

先阅读 [README](README.md)、[小组分工](docs/collaboration.md)和[数据交付约定](docs/data-contract.md)。

## 分支与提交

1. 从最新 `main` 建立任务分支，例如 `data/source-name`、`preprocess/text-cleaning`、`analysis/event-window`、`frontend/timeline`。
2. 每个分支解决一个具体任务，提交前运行 `python scripts/check_repository.py`。修改采集与检查代码后，对相关来源验证；不在 CI 自动下载大语料。
3. 推送自己的分支，通过 Pull Request 合并到 `main`，请相关模块同学检查数据口径或接口。
4. PR 说明改动、数据来源、验证方法、尚未解决的问题。合并前同步目标分支，处理冲突；不要覆盖别人的提交。

建议提交消息使用 `data:`、`preprocess:`、`analysis:`、`frontend:`、`docs:`、`fix:` 等前缀。目录是职责边界，不是禁止跨目录修改；接口变化应同步文档与使用方。

## 数据与运行产物

- 课程数据和补充资料分别存放，沿用各自 `source_id`、`source_role`、时间和采样信息。
- 不原地修改原始文件；处理结果写到 `data/processed/<course|supplementary>/`，前端文件写到 `data/exports/<course|supplementary>/`。
- 不提交原始语料、下载中的文件、依赖目录、环境配置或生成的大文件。提交可复现脚本、来源说明和必要的聚合统计。
- 不把对话路径数、消息出现次数、去重后记录数混用；存档取样数量不能冒充完整活动量。
- 题目中的政治倾向与社区标签的定义应由分析同学明确；采集阶段不擅自给个人打政治立场标签。

现有来源的限制已写入两份[数据检查报告](reports/README.md)。未来新增来源，先登记 `data/registry.json` 并建立独立 manifest，再提供小样本和字段说明给下游。
