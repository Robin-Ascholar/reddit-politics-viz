# 分析模块

负责主题模型或词嵌入、情感对比、事件窗口与活动量、跨社区参与/互动指标，以及分析发现验证。代码放本目录，推理过程和交互证据放 `reports/`。

围绕[三个必答问题](../../docs/course/README.md)定义任务；先明确社区/用户标签、分母、时间窗口与缺失关系，再交付可视化指标。输入与导出遵循[数据约定](../../docs/data-contract.md)，不把补充样本与课程语料混算。

## 数据分析分工

| 编号 | 分析模块 | 推荐方法 | 对应前端 |
| --- | --- | --- | --- |
| A1 | 主题发现 | TF-IDF + NMF，词嵌入作为增强对照 | V2 |
| A2 | 情感分析 | [VADER 词典法](sentiment/README.md)，未人工验证 | V4 |
| A3 | [差异词分析](differential_words/README.md)（已冻结，联动转 A6） | 加权 Log-Odds + 文档出现率 | V3 |
| A4 | [时间与事件分析](time_events/README.md)（已冻结，联动转 A6） | 时间窗口、相对变化率、主题分布变化 | V1、V2 |
| A5 | [社区关系分析](../../reports/A5/README.md)（已冻结；补充参考层） | 真实关系聚合、NetworkX | V5 |
| A6 | [证据提取与数据导出](evidence_export/README.md)（数据侧完成；前端联调待做） | 代表性文本、统一数据接口 | 全部视图 |


[A1 主题发现](topic_discovery/README.md)
