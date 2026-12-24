# 检查入口

从仓库根目录执行：

```bash
python scripts/download_release_data.py
python scripts/check_repository.py
python scripts/check_repository.py --require-data
python scripts/inspect_course.py
python scripts/inspect_supplementary.py
```

默认结构检查只依赖标准库，克隆后不用下载语料即可运行；`--require-data` 额外核验已登记原始文件和时间子集的大小与 SHA-256，需要先完成数据下载。

`inspect_course.py` 逐条扫描课程语料，输出独立统计和课程数据检查报告。`inspect_supplementary.py` 需 pyarrow，检查近期参考语料并导出严格时间子集。两者不会把来源合并。

`scripts/download_release_data.py` 从已上传的 GitHub Releases 恢复精确数据快照；`scripts/package_data_release.py` 仅用于将本地已校验数据打包发布，包内保留原文件路径，课程与补充来源分别打包。

## 导出 V3 / V4 / V5 定向前端 JSON

在仓库根目录运行 `python -X utf8 scripts/export_targeted_frontend_data.py`。脚本只读取已冻结的 A2/A3/A5 正式表，生成四份静态 JSON：

- V3 自然构成：`src/frontend/public/data/term_comparison_natural.json`，来自 `reports/A3/E3_稳定性/E3_自助法_主榜.csv`；
- V3 来源平衡 R3：`src/frontend/public/data/term_comparison_r3.json`，来自 `reports/A3/E5_正式分析与交付/E5_源平衡_bootstrap_主榜.csv`；
- V4 情感分布：`src/frontend/public/data/sentiment_distribution.json`，来自 A2 正式分布；
- V5 社区互动：`src/frontend/public/data/community_interaction.json`，来自 A5 正式网络表。

两份 V3 文件顶层都是 `{meta, records}`，口径分开，不改写旧试算版 `term_comparison.json`。导出时统一为前端方向：`zScore` 与 `delta` 取 A3 原值相反数，`ciLow/ciHigh` 同时取反并交换上下界，因此正=自由派、负=保守派；`qBh` 仍为 `q_boot_BH`，`wloMain` 仍为 A3 主检验标记。记录中的 `conservative`/`liberal` 各有 `count`、`docCount`、`rate`。自然口径是原始非负整数 token 次数、正文数和正文出现率；R3 的 `count/docCount/rate` 是固定来源标准化权重下的加权估计，可能有小数，文件顶层及每条记录均以 `weighted: true` 标注。两份文件都表示静态总体，筛选后不得重算或复用作子样本统计量。

字段与口径另见 `reports/A6/V3_A3正式版前端JSON交付.md`；V4/V5 的字段口径见 `reports/A6/V4_V5_定向补充交付.md`。导出校验会检查行数/唯一词、主检验标记、方向与 CI、自然/加权字段及文档出现率分母。

## 恢复 A3 完整词表

在仓库根目录运行 `python scripts/download_a3.py`，将 E3 自助法和 E5 分主题 bootstrap、总体、源平衡四份超过 5 MiB 的 CSV 恢复到 `reports/A3/` 原目录。脚本优先读取本地 Git 历史，缺少对应提交时从 GitHub 下载，逐份校验 SHA-256，保留已有文件。

## 导出 V1 / V2 / V6 的 A4 非 test 与 A6 静态 JSON

在仓库根目录运行：

```powershell
python -X utf8 scripts/export_a4_a6_frontend_data.py
```

脚本只读冻结的 A4 正式表、A6 代表性证据表和工作区完整索引，按 A6 v1.0 契约生成可直接 fetch 的静态文件：

- `src/frontend/public/data/a4_activity.json`：A4 活动量，10,418 条；
- `src/frontend/public/data/a4_topic_series.json`：A4 主题时序，5,486 条，保留 `share=null` 的零分母与低主题命中原始值；
- `src/frontend/public/data/a4_event_stats.json`：13 个事件、56 条窗口汇总、182 条 28 天事件主题变化；
- `src/frontend/public/data/a6_evidence.json`：1,222 条 A6 代表性证据，全部非 test，保留 31 个源字段与字段字典；
- `src/frontend/public/data/a6_share_index_manifest.json` 与 `src/frontend/public/data/a6_index/*.json.gz`：完整非 test 索引（220,162 行 × 49 列）的 104 个 `quarter × g` gzip 分片及字节数/SHA-256 清单。

分片生成额外需要本地完整 `A6_分享实体索引.csv.gz`，默认位于工作区的 `数据分析/证据提取与数据导出/E1_统一实体索引/`，也可用环境变量 `A6_INDEX_CSV_GZ` 指定。脚本绝不发布 670 条 test 行，不重算统计量，不并入 A5。字段、状态、直接 fetch/解压示例与 test 静态边界见 `reports/A6/V1_V2_V6_A4_A6前端JSON交付.md`。校验：

```powershell
python -X utf8 -m unittest tests.test_a4_a6_frontend_export -v
```
