# 预处理输出

按 `course/` 和 `supplementary/` 分开写入。每个处理包附来源、输入 manifest、清洗/去重规则、记录数和输出校验值，见[数据交付约定](../../docs/data-contract.md)。这里只保留说明，数据由管线本地生成。

处理命令、每张表的单位、质量标记和验证方法见[预处理运行说明](../../src/preprocessing/README.md)。来源记录与清洗正文分表，文本资格和时间资格分别保留。生成的 Parquet、manifest 和 JSON 统计不提交 Git，可用 report_quality 模块导出聚合 Markdown 报告到 reports/。

## 包位置

| 来源 | 本地目录 | 分析入口 |
| --- | --- | --- |
| 课程主体 | `course/reddit_ideology_v1/` | documents 做去重文本输入；records 做社区/时间统计；text_sample 为每社区 500 条的联调样本 |
| 2024 补充 | `supplementary/binghamton_2024_election/` | documents/messages；paths 和 path_messages 保存路径结构与每次出现 |
| 2025/2026 存档样本 | `supplementary/arctic_shift_probes/` | documents/records；comment_relations 保存父节点解析状态 |

新工作区先恢复 Release 原始数据，再运行管线重建本目录；只执行 git pull 不会下载这些处理包。全量运行结果和 Python 读取示例见[交付说明](../../reports/预处理交付说明.md)。
