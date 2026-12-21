# A5 社区关系分析：复现与阅读说明

本目录已完成 A5 v1 的 **E0–E6**：数据审计、跨社区参与网络、社区对归一化与配置零模型、桥梁账号与不确定性、固定证据样例、稳健性、正式表和验收。

**先读[报告.md](报告.md)，再看[实验设计.md](实验设计.md)。** 核心边界：A5 主结果来自 2024 补充参考语料 `supplementary_reference` 的**跨社区参与共同活跃**，不是课程指定语料，不是直接回复，不是跨政治倾向互动，也不是因果影响。

## 1. 目录

仓库版脚本和依赖在 [src/analysis/community_relations](../../src/analysis/community_relations)，结果写入 reports/A5。仓库保留完整本地运行的验收记录。原始数据、缓存、消息与帖子索引、E0 账号描述、含用户名的 E2 表和本地哈希清单未上传。复验前请备好原始数据并从 E0 依次运行。

| 路径 | 内容 |
|---|---|
| `实验设计.md` | 预注册式设计草案、数据边界、指标与判定规则 |
| `报告.md` | E0–E6 最终报告：结果、限制、V5 口径 |
| `a5lib.py` | 路径、版本、种子、哈希、BH、输出工具 |
| `e0_data_audit.py` | E0：原始校验/恢复路径、时间过滤、消息/帖子指纹、账号/社区/关系可用性索引 |
| `e1_relation_decision.py` | E1：候选关系类型判定；主关系为无向跨社区参与 |
| `e2_thresholds.py` | E2：门槛网格、确认自动账号、主口径冻结、账号整簇 bootstrap |
| `e3_pairs_null.py` | E3：Jaccard/Lift/超几何、curveball 配置零模型、NetworkX 探索性中心性、分级 |
| `e4_accounts.py` | E4：expH、跨社区占比、账号内消息重抽样区间、指标排序比较 |
| `e4_evidence_sample.py` | E4 证据固定抽样框（下界前12账号，每账号每社区最多2条） |
| `e4_evidence.py` | E4 单人 AI 辅助开放编码与证据表（单类互斥；非全语料估计） |
| `e5_robustness.py` | E5：重复单位、门槛、社区构成、自动账号规则、时间半段等敏感性 |
| `e6_finalize.py` | E6：正式表、分级、主要发现、元数据、V5 交接契约 |
| `make_figures.py` | 图1–图6 |
| `verify_outputs.py` | 独立验收与 SHA-256 产物清单 |
| `requirements_A5.txt` | 本次实际运行版本 |
| `E0_数据口径与对账/` … `E6_正式分析与交付/` | 各阶段输出，正式交付在 `E6_正式分析与交付/` |
| `cache/` | 中间缓存（消息正文、账号映射私有表、bootstrap/零模型抽样），可重建；不对外当正式表 |

## 2. 环境与复现顺序

本次运行环境：Windows、Python 3.11.9、numpy 2.4.6、pandas 3.1.2、scipy 1.17.1、networkx 3.6.1、matplotlib 3.11.2、pyarrow 23.0.0。

```powershell
cd src/analysis/community_relations
python -m pip install -r requirements_A5.txt
python -X utf8 e0_data_audit.py
python -X utf8 e1_relation_decision.py
python -X utf8 e2_thresholds.py
python -X utf8 e3_pairs_null.py          # 可加 --reuse-null 复用已保存的两次零模型抽样
python -X utf8 e4_accounts.py
python -X utf8 e4_evidence_sample.py
python -X utf8 e4_evidence.py
python -X utf8 e5_robustness.py
python -X utf8 e6_finalize.py
python -X utf8 make_figures.py
python -X utf8 verify_outputs.py
```

E0 默认读取 `reddit-politics-viz/data/supplementary/binghamton_2024_election/raw/train-00000-of-00001.parquet`。本次已把从源镜像重新取得且 SHA-256 与 manifest 一致的文件恢复到该输入路径；原始归属仍是 `reddit-politics-viz` 的补充参考数据，不是 A5 输出。若重新克隆缺该文件，按上游 `data/supplementary/binghamton_2024_election/manifest.json` 下载并校验。

种子：主账号 bootstrap `20261221`、B=500；配置零模型 `20261221+3`、B_NULL=200；账号 expH 消息重抽样 `20261221+5`、B=500。脚本会覆盖同名派生输出，不修改 A1–A4 冻结产物。

## 3. 冻结口径（实际运行后）

- **数据**：严格时间 `[2024-07-01, 2024-12-01)`，173,471 行、818,542 次出现 → 421,310 条唯一消息指纹、17,280 条帖子代理、96,467 个有效消息作者。
- **主关系**：账号—社区二部图，投影为无向社区共同活跃网络。直接回复/引用无字段，不建；同帖共现、社区发现、A1–A3 标签迁移不运行。
- **主门槛**：去重有效消息总数 `m=5`，每社区 `r=1`；确认自动账号仅 4 个从主口径移除。主口径 N=19,831、桥梁 4,458、k=1..7。
- **支持量**：`c_ab≥10` 且 `n_a≥30,n_b≥30`，96/253 对支持；157 对低支持不进入默认结论。
- **评分**：社区对主效应 Jaccard；同时必报 raw c、n_a/n_b/N、边际独立 Lift 与 curveball 配置零模型。两者期望不同，不混为一谈。
- **分级**：A 双基线一致 33 对；B 仅配置零模型有正信号 16 对；C 描述性但未校准支持 47 对。
- **账号**：主分数 expH，另报 k、W、跨社区占比；expH 区间来自账号内消息多项重抽样，稳健抽样框按 CI 下界前12。
- **证据**：110 条/12 账号/19 社区，单人 AI 辅助开放编码；不是总体比例、不是独立双人标注。

## 4. 快速入口

- 正式社区对：`E6_正式分析与交付/A5_社区对_共参与.csv`（A 级：`.../A5_社区对_A级_top20.csv`；B 级：`.../A5_社区对_B级_条件性.csv`）
- 正式账号：`E6_正式分析与交付/A5_账号_主口径.csv`、`A5_账号_桥梁.csv`、`A5_账号_高稳健桥梁_top20.csv`
- 证据：`E6_正式分析与交付/A5_内容证据样本.csv`、`A5_内容证据_分类汇总.csv`
- 结论与限制：`报告.md`；机器可读主要发现：`E6_正式分析与交付/A5_主要发现.csv`
- V5 交接：`E6_正式分析与交付/A5_V5交接contract.json`
- 验收：`E6_正式分析与交付/A5_验收.json`、根目录 `验收汇总.json`、根目录 `产物清单_SHA256.csv`
- 阶段摘要：`E0_数据口径与对账/A5_E0_摘要.md`、`E1_关系类型与聚合/E1_说明.md`、`E2_活跃门槛与支持量/E2_说明.md`、`E3_社区对与零模型/E3_说明.md`、`E4_桥梁账号与证据/E4_说明.md`、`E5_稳健性/E5_说明.md`

## 5. 原设计到实际运行的调整（如实披露）

1. 原设计把“名字像 bot/robot”作为预筛；E0 看到 104 个候选后逐条抽查，发现多数是普通账号，E2 改为仅移 4 个有明确模板/自述的自动账号，其余保留；R4 做包含/全删敏感性。
2. 账号级 expH 的区间改为“账号内消息多项重抽样”，因为账号整簇重抽只会复制固定账号属性，不能表达排名可靠性；社区对仍用账号整簇 bootstrap。
3. 证据抽样框从 expH 点估计前12改为 **expH CI 下界前12**，因为点估计前列多为 W=5–16 小样本、区间极宽。抽样规则不看内容/立场。
4. 未运行同帖共现、社区发现、回复网络、A1–A3 标签迁移；原因与边界写在报告/`E5_结果.json`，不能当阴性结果。
5. 内容编码为 A5 助手单人 AI 辅助，不是独立人工双标；不能宣称人工一致性或总体主题比例。

## 6. 交付边界

本目录完成了 A5 的 E0–E6 方法、统计、证据、图和报告；**没有修改主前端 V5 源码**。前端接入请按 `报告.md` 第六节和 `A5_V5交接contract.json`：课程主视图显示关系字段缺口，补充层单独标记 `supplementary_reference`，对称共同活跃矩阵不画有向箭头，不用模拟 `reference` 填充。
