# 分析模块

本目录包含预处理阶段的描述性探索与交接基线，以及 A1–A6 正式分析模块。探索基线和 V3 试算保留供复现与对照；正式分析与前端交接以对应模块的冻结结果和 A6 接口为准。

## 前期探索与结果分析接口

已提供质量感知的描述性探索：时间覆盖、长度、来源构成与集中度、按月份及来源配平的用词基线、换种子稳定性，以及 7/14/30 天事件窗口。模型输入的读取、文章级预测回连和独立交接验证也在本目录。真实结果见[探索报告](../../reports/预处理质量与探索性分析.md)，口径与接手步骤见[分析交接](../../docs/analysis-handoff.md)。

```bash
python -m pip install -r requirements-analysis.txt
python -m src.preprocessing.prepare_analysis --source all
python -m src.analysis.exploratory
python -m src.analysis.verify_handoff
```

exploratory.py 只计算可解释的描述统计和英文词文档出现率，不计算主题模型或词嵌入、情感标签及个人政治倾向；关键词仅作事件候选检索。主题、情感、同话题比较和交互发现见下方 A1–A6 模块；原始记录、正文和词块的统计单位应保持区分。

围绕[三个必答问题](../../docs/course/README.md)定义任务；先明确社区/用户标签、分母、时间窗口与缺失关系，再交付可视化指标。输入与导出遵循[数据约定](../../docs/data-contract.md)，不把补充样本与课程语料混算。

## V3 真实词汇统计与试算交付

新增 `lexical.py` 从完整模型正文计算词频、文档出现率和可配置的加权 Log-Odds，并交付小型聚合 JSON/CSV。先验参数和 S3 为试算方案，等待分析负责人确认；主结果按时间配平，不是全量文章估计。见 [V3 交接说明](../../docs/v3-lexical-handoff.md)。

```bash
python -m src.analysis.lexical
python -m src.analysis.lexical_diagnostics
python -m src.analysis.verify_lexical
python -m src.analysis.lexical_report
```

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
