# 预处理输出

按 `course/` 和 `supplementary/` 分开写入。每个处理包附来源、输入 manifest、清洗/去重规则、记录数和输出校验值，见[数据交付约定](../../docs/data-contract.md)。这里只保留说明，数据由管线本地生成。

处理命令、每张表的单位、质量标记和验证方法见[预处理运行说明](../../src/preprocessing/README.md)。来源记录与清洗正文分表，文本资格和时间资格分别保留。生成的 Parquet、manifest 和 JSON 统计不提交 Git，可用 report_quality 模块导出聚合 Markdown 报告到 reports/。
