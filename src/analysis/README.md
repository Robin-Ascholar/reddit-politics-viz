# 前期探索与结果分析接口

已提供质量感知的描述性探索：时间覆盖、长度、来源构成与集中度、按月份及来源配平的用词基线、换种子稳定性，以及 7/14/30 天事件窗口。模型输入的读取、文章级预测回连和独立交接验证也在本目录。真实结果见[探索报告](../../reports/预处理质量与探索性分析.md)，口径与接手步骤见[分析交接](../../docs/analysis-handoff.md)。

```bash
python -m pip install -r requirements-analysis.txt
python -m src.preprocessing.prepare_analysis --source all
python -m src.analysis.exploratory
python -m src.analysis.verify_handoff
```

exploratory.py 只计算可解释的描述统计和英文词文档出现率。未计算主题模型或词嵌入、情感标签及个人政治倾向；关键词仅作事件候选检索。最终结果分析同学继续实现模型、同话题比较、情感有效性检查和交互发现。原始记录、正文和词块的统计单位应保持区分。

围绕[三个必答问题](../../docs/course/README.md)定义任务；先明确社区/用户标签、分母、时间窗口与缺失关系，再交付可视化指标。输入与导出遵循[数据约定](../../docs/data-contract.md)，不把补充样本与课程语料混算。

## V3 真实词汇统计与试算交付

新增 `lexical.py` 从完整模型正文计算词频、文档出现率和可配置的加权 Log-Odds，并交付小型聚合 JSON/CSV。先验参数和 S3 为试算方案，等待分析负责人确认；主结果按时间配平，不是全量文章估计。见 [V3 交接说明](../../docs/v3-lexical-handoff.md)。

```bash
python -m src.analysis.lexical
python -m src.analysis.lexical_diagnostics
python -m src.analysis.verify_lexical
python -m src.analysis.lexical_report
```
