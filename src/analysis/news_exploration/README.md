# A7 新闻探索空间｜数据处理与降维聚类

为「交互式政治新闻探索空间」（星图、框选联动、主题河流图、缩略图、时间动态）
提供数据层。基于数据组已有的 **13 维主题权重**做去重、二维投影、聚类与摘要，
输出前端可直接读取的 JSON。**不重新训练主题模型，A1–A6 冻结数据保持不变。**

## 职责边界

- 本模块（Python 侧）：正文去重、PCA/UMAP 投影、聚类、关键词/代表新闻、JSON 输出与质检。
- 前端同学：页面、星图、框选、缩略图、河流图、多视图联动、部署。
- 数据组：提供全量「A6 分享实体索引」（含 13 维权重），该文件按数据契约不进 git。

## 目录结构

```
news_exploration/
├── a7lib.py          # 路径、常量、配置与辅助函数
├── mock_data.py      # 结构对齐 A6 索引的模拟数据
├── data_io.py        # 模拟/正式数据加载与校验
├── pipeline.py       # 去重 -> 投影 -> 聚类 -> 簇摘要
├── export_json.py    # 四个 JSON 导出与质量检查
├── plot_diagnostic.py# 投影诊断散点图
├── run_pipeline.py   # 命令行入口
├── input/            # （本地）放数据组全量索引，git 忽略
└── output/           # （本地）生成产物，git 忽略
```

## 环境与安装

需要 Python 3.13（当前环境已验证），核心依赖：
`numpy pandas scikit-learn scipy joblib umap-learn`。

```bash
python -m pip install pandas scikit-learn scipy joblib umap-learn
```

## 运行

所有命令从仓库根目录执行，加 `-X utf8` 保证中文输出正常。

```bash
# 模拟数据 + PCA（默认）
python -X utf8 -m src.analysis.news_exploration.run_pipeline

# 模拟数据 + UMAP
python -X utf8 -m src.analysis.news_exploration.run_pipeline --projection umap

# 正式数据：读取数据组全量索引（pkl 或 csv.gz 均可）
python -X utf8 -m src.analysis.news_exploration.run_pipeline \
    --source index --index path/to/A6_分享实体索引.csv.gz

# 诊断散点图（读取已落盘的点数据）
python -X utf8 -m src.analysis.news_exploration.plot_diagnostic
```

常用参数：`--n-clusters`（默认 13）、`--max-points`（星图分层采样上限，
默认 20000；0 表示全量）、`--mock-shares`（模拟分享条数，默认 2000）、`--seed`。

## JSON 接口（output/）

| 文件 | 内容 | 关键字段 |
|---|---|---|
| `a7_news_points.json` | 星图点，每个去重正文一条 | bodyId、bodyHash、x、y、clusterId、primaryTopic、shareTotal、shareByGroup、firstSeenUtc、date、quarter、source、url、sentiment |
| `a7_clusters.json` | 聚类摘要 | size、shareCount、shareByGroup、groupSharePct、centroid、topTopics、keywords、representativeNews |
| `a7_topic_river.json` | 主题 × 季度 | quarters；每个主题 series：weight（季度权重和）、share（份额） |
| `a7_manifest.json` | 接口/参数/质检 | config、colors、qualityChecks、fieldNotes |

社区口径：`shareByGroup` 用 `liberal`/`conservative` 小写全称；颜色锁定
自由派 `#1677ff`、保守派 `#cf3339`、未知 `#8c8c8c`。

## 两种投影取舍

- **PCA（默认）**：完全确定、跨平台可复现、有解释方差比，便于报告与核对；
  但 13→2 维信息损失大（模拟数据前两维约解释 18%），中心簇重叠、框选可读性一般。
- **UMAP（推荐用于探索星图）**：非线性，簇紧凑、分离清晰，利于框选联动；
  已固定 `random_state` 与 `compatibility_layout=True`，但本质含随机性，
  跨版本/平台不保证完全一致。

建议：正式数据两种都跑，PCA 用于可复现核对，UMAP 作为星图主视图。

## 正式数据接入步骤

1. 向数据组索取 `A6_分享实体索引.csv.gz`（或 `.pkl`），放入 `input/` 或用 `--index` 指定。
2. 加载器会校验必需列并规范化 `is_test/body_id` 类型。
3. 管线自动过滤 `is_test`、按 `body_hash` 去重，再投影聚类输出 JSON。
4. 超过 `max_points` 时按主主题分层采样，manifest 记录 `sampled` 与 `totalBodies`。

## 正式数据结果（A7-v1.0，已验证）

- 输入：A6 全量索引 220,832 分享（非测试 220,162），去重正文 219,191 篇。
- 星图按主主题分层采样到 19,941 点（max_points=20000），13 个聚类，质检 8 项全过。
- 关键词基于 A3 `t1_counts` 真实词频，按簇内/全库份额 lift 提取（要求簇内至少
  6% 文档、且不少于 8 篇出现），可解释性良好。
- 代表新闻 `excerpt` 为正文开头规范化摘录（来自 `texts`）。
- PCA 前两主成分解释方差 15.43% / 13.08%；UMAP 全流程约 57 秒，簇结构更清晰，
  正式星图推荐 UMAP。
- 数据保守派约 90%、自由派约 10%，群体着色呈不平衡，属真实情况而非缺陷。

## 仍未做的可选项

- 分工第 3 项 Sentence-BERT + UMAP + HDBSCAN 语义方案当前未纳入；
  环境已具备 torch，后续可扩展（输入用 `texts`，聚类可换 HDBSCAN）。
