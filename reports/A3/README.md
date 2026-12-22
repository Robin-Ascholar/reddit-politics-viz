# A3 差异词分析：复现与阅读说明

[复现代码](../../src/analysis/differential_words/)与统计快照分开保存。正文索引、证据片段、矩阵和缓存仅在本地复算生成。实验设计见 [实验设计.md](实验设计.md)，正式结果和限制见 [报告.md](报告.md)。**先读报告，再按需查 CSV；不要把 `E5_总体Top30_*_原始自然构成.csv` 直接当成干净的 political lexicon。**

## 收口决定

A3 v1 已冻结 E0–E5 的方法、结果和报告。自然构成主榜有 8,433 个词，共同来源平衡主榜有 1,478 个词。两者的样本和支持量不同，不能把数量差解释为来源造成的效应。原始榜单含网页模板和媒体痕迹，不能直接当作政治立场词典。

A6 负责统一各范围的字段、版本和分母，补齐 13 个主题的元数据与来源加权信息，建立词项、正文指纹和分享记录的映射，提取代表性文本并导出前端数据。V3 到 V6 的跳转、筛选范围对账、低支持提示及 test 隔离须在 A6 验收。未预计算的组合筛选不得沿用总体置信区间和显著性。

## 1. 目录

| 路径 | 内容 |
|---|---|
| `a3lib.py` | 统一分词口径、WLO、文档出现率、BH、支持量门槛、31 个审计后隐藏的网页模板 token |
| `a3analysis.py` | 正文级稀疏矩阵、加权聚合 |
| `bootstrap.py` | 正文指纹簇 bootstrap（支持 0/1 与来源平衡权重） |
| `e0_build.py` | 校验原始 JSON 与 A1 哈希，建立正文索引、分词计数矩阵 |
| `e1_scores.py` | M0 每万词差、M1 平滑 Log-Odds、M2 WLO-DP、M3 文档级 WLO |
| `e2_terms.py` | T0 无停用词 vs T1 通用停用词 vs T1a 去网页 chrome；支持量网格 |
| `e3_stability.py` | 分享/长度权重、正文两半、先验强度、|δ| vs |z| 排序 |
| `e3_bootstrap.py` | 自然构成总体：21411 个合格词的 500 次正文簇 bootstrap |
| `e4_sensitivity.py` | 时间、共同来源、来源标准化、去头部来源、13 主题内比较 |
| `e5_source_bootstrap.py` | 来源平衡 R3 的 500 次正文簇 bootstrap |
| `e5_topic_bootstrap.py` | 13 个主题各自的 500 次正文簇 bootstrap |
| `e5_finalize.py` | 导出 V3 字段、Top 表、240 条原文证据、验收 |
| `e5_audit.py` | 对自然构成 Top30×2 的单人上下文分类审查 |
| `e5_time.py` | 年度方向复查与大选前后 28 天窗口（探索性） |
| `make_figures.py` | 报告图 1–3 |
| `E0_数据口径/` … `E5_正式分析与交付/` | 各阶段 CSV/JSON/图 |
| `cache/` | E0 生成的中间缓存，约 1.7 GB，可删后由 `e0_build.py` 重建 |

## 2. 运行环境

本次实际运行使用 Windows 下的 Python 3.11.9，依赖 numpy、pandas、scipy、scikit-learn、joblib、matplotlib；不需要 GPU，不需要联网。在仓库 src/analysis/differential_words 目录执行下列命令，结果写入 reports/A3 并覆盖快照。

## 3. 复现顺序

```powershell
python e0_build.py            # 约 6–7 分钟：校验原始正文、建 75220 词矩阵
python e1_scores.py
python e2_terms.py            # 约 3 分钟：额外统计停用词表
python e3_stability.py
python e3_bootstrap.py        # 约 80 秒，500 次
python e4_sensitivity.py      # 约 30 秒
python e5_source_bootstrap.py # 约 40 秒，500 次
python e5_topic_bootstrap.py  # 约 2 分钟，13×500 次
python e5_finalize.py         # 依赖上面的总体/来源 bootstrap 已完成
python e5_audit.py            # 依赖 e5_finalize 的 Top30
python e5_time.py             # 依赖 e5_finalize 的总体表
python make_figures.py
python verify_outputs.py
```

随机性：两半切分和无权重 bootstrap 使用 `SEED=20261221`；来源平衡 bootstrap 使用 `SEED+3`；主题 bootstrap 使用 `SEED+主题编号`。重复运行会覆盖同名输出。

`e0_build.py` 读取：

- 原始正文：`仓库根目录/data/course/raw/reddit_ideology_v1/all_articles/{Conservative,Liberal}.json`
- A1 冻结索引：`仓库同级的 数据分析/主题发现/E4 多标签阈值实验/frozen_v1/记录索引.csv`
- A2 关联主题：`仓库同级的 数据分析/情感分析/正式联动.csv`

不修改上述任何输入，也不修改 V3 前端。所有新产物只写在本目录。

## 4. 冻结口径

- 正文指纹 `hash` 是一篇文章；同一社区内同文多分享只保留最早一条作为主观测，`share_count` 保留用于分享加权敏感性。两社区共有 932 个正文指纹，作为同一簇进入 bootstrap。
- 只用非 test：220,162 条分享、219,191 个正文指纹；C 198,642 篇、L 21,471 篇（按社区各计一次共有正文）。
- T1a：小写、`[a-z]{2,}` token；移除通用英文停用词但保留 `not/no/nor/neither/never/without/cannot/none` 等否定；再隐藏 31 个经上下文审计的网页 chrome token（`WEB_CHROME`，见 `a3lib.py`）。隐藏 token 仍留在词数分母中。**T1a 是看到原始榜单并审查后才冻结的，原始 T1 结果也保留，不能把 T1a 当预注册分词。**
- 先验：`a0 = 0.005 × (N_C + N_L)`，约 92.1 万伪 token；`a_w` 按合并语料的词频分配。每个范围单独重估。
- 支持量：每侧命中正文 `n>=20` 且该侧出现率 `>=0.05%`。
- 主检验：正文簇 bootstrap 500 次；用 500 个重抽 δ 的标准差算双侧正态近似 p，再在合格词内做 BH FDR。主榜条件为 `q<0.05` 且百分位 95% 区间不含 0。解析 Monroe 方差只用于 E3 排序对照，不用于最终显著性。
- 方向：`delta = logit_C - logit_L`，正数偏 C，负数偏 L。文档出现率 `p_g=n_g/M_g`，`prev_diff=p_C-p_L`。

## 5. 和最初实验设计相比的实际决定

1. **最终按 bootstrap z 展示，不按 |δ|。** E1/E3 发现 |δ| 会把极稀有、出现率仅 0.1%–4% 的词推到最前；|δ| 与 |z| 的 Top50 重合仅 0.05/0.06。因此 E3 冻结按精度与效应综合的 z 排序，δ 始终并列展示。最初草案的「按 |δ| 排序」被实验否定。
2. **分词先 T1，后加一次模板审计成 T1a。** 原始 T1 榜单含 `advertisement/com/pic/newsletter` 等；审计 31 个无歧义网页 chrome 后隐藏，再冻结主分析。T0、T1 结果保留，T1a 不是完全干净的词典，残余作者名、募捐文案和重复标题仍在 E5 报告为数据限制。
3. **T2 词形还原、T3 双词短语未执行。** 它们是可选增强；本次没有安装 WordNet 语料，而 T1a 的 unigram 已能让 V3 按同一字符串回查。因此不声称完成了 T2/T3。
4. **补充了来源平衡 R3 的 bootstrap 和 13 主题 bootstrap。** 原始设计只有总体主检验；看到 R0 的强来源构成后，对 R3 同权重做了 500 次簇重抽样，避免只用解析 z 解释来源标准化结果。
5. **时间分析只作探索。** 年度结果暴露出文本很可能不是分享时点的历史快照：2011 年分享正文里已出现 `covid`（C 12.9% 正文、L 2.35%），所以不把年度方向变化解释为舆论/用语随时间的真实变化；事件窗口 L 只有 120–306 篇，也不作因果或趋势结论。

## 6. 最快的阅读入口

- [报告.md](报告.md)：结论、实验数字、限制、V3 建议。
- `E5_正式分析与交付/E5_总体_全部合格词.csv`：自然构成 21,411 个合格词的 δ、区间、q、双边次数/出现率、两种判定标记。
- `E5_正式分析与交付/E5_源平衡_全部合格词.csv`：16,871 个来源平衡合格词，同字段。
- `E5_正式分析与交付/E5_分主题_全部合格词_bootstrap.csv`：13 个主题各自的 bootstrap 结果。
- `E5_正式分析与交付/E5_人工审查_Top60.csv`、`E5_人工审查_分类汇总.csv`：原始 Top60 的单人审查。
- `E5_正式分析与交付/E5_证据样本.csv`：原始 Top30 的词在 C、L 各 2 条原文片段，共 240 行。
- `E5_正式分析与交付/E5_验收.json`：导出对账、证据包含词、非 test 等检查。

## 7. 交付边界

已完成 A3 的 E0–E5 分析、导出和验证；**没有改主应用 V3 源码**。`E5_总体Top30` 的原始自然构成榜可作来源/社区生态的发现问题，但不能在没有警示与范围切换的情况下直接作为「保守派/自由派政治语汇」上线。正式展示应先确定是看 R0 自然构成还是 R3 来源平衡，并同时显示区间、支持量和审计标签。
