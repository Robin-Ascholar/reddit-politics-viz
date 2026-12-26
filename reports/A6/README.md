# A6 证据提取与数据导出

本目录是 A6 v1.0 的本地工作副本与交付入口。A1–A5 冻结产物只读；A6 不重训模型、不重算显著性、不改主前端。

## 先读什么

- 结论、口径与限制：**[报告.md](报告.md)**
- 方法与验收设计：**[实验设计.md](实验设计.md)**
- 范围口径卡：`E0_数据口径与对账/A6_E0_范围登记.csv`
- 机器可读契约：`E3_导出契约/A6_数据契约.json`
- 验收汇总：`E5_正式交付/A6_验收.json`
- 给前端的交付说明（接收分支、可直接发送的措辞）：**[交付说明_前端.md](交付说明_前端.md)**
- A4/A6 可直接 fetch 的静态 JSON、V1/V2/V6 对接方式与非 test 分片索引：**[V1_V2_V6_A4_A6前端JSON交付.md](V1_V2_V6_A4_A6前端JSON交付.md)**
- V5 跨阵营共同参与（2024 补充参考层：逐条语境复核、社区方向证据与 Atlas/课程页接入）：**[V5跨阵营共参与.md](V5跨阵营共参与.md)**

## 一句话结果

- 统一索引：220,832条分享×49列；非test 220,162条 / 219,191篇唯一正文；test 670条显式隔离。
- 证据表：1,222行（78主题高分示例 + 460词项出现示例 + 216事件样例 + 468议题对样例），涉及991个不同非test分享；C/L各611行；只导出短摘录。
- 41/41项联动/分母/隔离断言通过。A1 E6含test、A4默认非test、A3是正文级、A5是独立补充层，已在契约中写明，不能混排。
- **完成的是数据侧与契约；主前端接入和浏览器联动验收尚未完成。**

## 目录

```text
证据提取与数据导出/
├── a6lib.py / e0_audit.py / e1_index.py / e2_evidence.py / e3_contract.py / e4_linkage.py / e5_finalize.py
├── lookup_evidence.py                 # V3任意合格词的按需原文证据
├── 实验设计.md / 报告.md / README.md
├── E0_数据口径与对账/                 # 资产盘点、口径卡、键对账
├── E1_统一实体索引/                   # 全量pkl/csv.gz（本地大文件）、字段字典、索引预览
├── E2_代表性文本/                     # A6_代表性文本.csv（主证据表）、覆盖JSON
├── E3_导出契约/                       # contract JSON、视图入口、13主题元数据、状态显示、字段字典
├── E4_联动验收/                       # 对账明细/CSV、状态分布、词项展开示例、筛选示例
└── E5_正式交付/                       # 验收JSON、SHA-256清单
```

## 最重要的文件怎么用

| 用途 | 文件 | 说明 |
| --- | --- | --- |
| 统一实体/回V6 | `E1_统一实体索引/A6_分享实体索引.pkl`（或`.csv.gz`） | `pd.read_pickle` / `pd.read_csv(compression='gzip')`；默认筛 `is_test==False` 或 `default_visible==True` |
| 原文证据卡 | `E2_代表性文本/A6_代表性文本.csv` | 以 `evidence_id` 唯一；`share_id/body_hash/body_id/term/topic_id/event_id/pair_a/pair_b` 回连；`excerpt`仅摘录 |
| 任意词项按需查 | `lookup_evidence.py --term follow` | 与A3同T1a词项规则；不传`--out`打印JSON；传`--out x.csv`落盘 |
| 主题元数据 | `E3_导出契约/A6_主题元数据.csv` | 13主题标签/完整名/上级类别 + A1 E6权重份额、涉及率、CI、等季度来源比较；含test基准，不用于A4非test列 |
| 视图接入 | `E3_导出契约/A6_视图入口.csv` + `A6_数据契约.json` | 各视图主表、scope、证据类型、状态字段与限制 |
| 低支持显示 | `E3_导出契约/A6_状态与显示规则.csv` | 状态/零分母/test隔离显示与禁用表述 |
| 验收核对 | `E4_联动验收/A6_E4_对账明细.json`、`E5_正式交付/A6_验收.json` | 41项通过；含关键最大误差与失败为0 |
| 本地复算 | `e0_audit.py`…`e5_finalize.py` | 上游完整数据存在时可重跑 |

## 复现

在 `数据分析/证据提取与数据导出/` 下用 Python 3.11（pandas/numpy/scipy/joblib；不需要pyarrow）：

```text
python -X utf8 e0_audit.py
python -X utf8 e1_index.py
python -X utf8 e2_evidence.py
python -X utf8 e3_contract.py
python -X utf8 e4_linkage.py
python -X utf8 lookup_evidence.py --term follow --out E4_联动验收/按需查询_示例.csv
python -X utf8 e5_finalize.py
```

依赖上游：`数据分析/主题发现/E4…/frozen_v1`、`E3…/E3_frozen_v1`、`E6…/frozen_v1`、`E7…/frozen_v1`；`情感分析/{正式V4,正式分布,正式季度}.csv`；`差异词分析/E5_正式分析与交付` 与 `cache`；`时间与事件分析/E6_正式分析与交付` 与 `cache/shares_enriched.pkl`（仅对账）；`社区关系分析/E6_正式分析与交付`。脚本内的路径相对本目录，上游路径见 `a6lib.py`。

## 仓库快照与本地文件的区别

仓库 `reports/A6/` 保存可读报告、契约、元数据、证据表和对账结果；**不包含**全量索引pkl（约107MB）、csv.gz（约42MB）、新闻全文与原文缓存。它仍足以查看证据、合同和验收结果。需要全量索引或重新抽取原文时，使用完整本地工作区（上游 `A1–A5` 的数据和 `A3/cache`）。

## 交付边界

- 已做：范围/键/分母审计、统一分享索引、4类课程新闻证据+A5独立入口、主题元数据、视图契约、状态显示规则、41项自动对账。
- 未做：主前端接入、页面视觉/交互/下载行为验收、人工代表性/情感标注、上游模型或置信区间重算。
- 详见报告第六节与 `A6_验收.json` 的 `not_done`。
