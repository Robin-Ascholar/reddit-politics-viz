# A6 证据提取与数据导出｜脚本快照

本目录与本地 `数据分析/证据提取与数据导出/` 的 A6 v1.0 脚本同步。
完整交付、口径、验收与限制见 [reports/A6/README.md](../../../reports/A6/README.md) 和 [报告](../../../reports/A6/报告.md)。

本地复现需要完整上游 A1–A5 与 A3 cache；仓库快照不含全量 news 正文、107MB 实体索引 pkl 或 csv.gz。复现顺序：`e0_audit.py` → `e1_index.py` → `e2_evidence.py` → `e3_contract.py` → `e4_linkage.py` → `e5_finalize.py`。
