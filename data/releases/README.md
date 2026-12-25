# 已上传的数据包

面向 A7 降维聚类的原始输入（A6 分享实体索引必给文件及 4 个 A3 缓存文件）见 [a7-inputs-2026-12-25](a7-inputs-2026-12-25/README.md)。5 个文件原样打包，ZIP 为 642,617,826 字节，SHA-256 为 `040bfa855d5fbb25a0b9a1d5de40a2501408eccc40e333b91270ce2b4c110415`，并附压缩包校验及包内逐文件校验。

预处理模型输入另见 [preprocess-2026-12-20-v1.2](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/preprocess-2026-12-20-v1.2)。三个来源各有独立的 `*-analysis-handoff-v1.2.zip`，包含完整模型分块、来源记录属性和已知关系表；不必先在本机重跑全部预处理。包大小、SHA-256 和直接下载地址见[交接清单](preprocess-2026-12-20-v1.2/manifest.json)，校验文件见 [SHA256SUMS](preprocess-2026-12-20-v1.2/SHA256SUMS)。解压及模型读取步骤见[分析交接](../../docs/analysis-handoff.md)。这些处理包与下述原始快照是不同层次，不能合并计数。

[打开数据 Release：data-2026-12-15](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/data-2026-12-15)。这些是真实数据附件，独立于源码。GitHub「Code → Download ZIP」以及普通 git clone 不包含它们。

| 附件 | 内容 | 解压位置 |
| --- | --- | --- |
| `course-reddit-ideology-v1.zip` | 原始、平衡、标注三版各两社区，共 6 个 JSON | 包内 `data/course/raw/reddit_ideology_v1/` |
| `supplementary-reddit-2024.zip` | 2024 原始 Parquet 和严格时间子集，共 2 个文件 | 包内 `data/supplementary/binghamton_2024_election/` |
| `supplementary-reddit-2025-2026-samples.zip` | 2025/2026 年两社区的 8 个原始 API 响应文件，含空响应，共 494 条记录出现 | 包内 `data/supplementary/arctic_shift_probes/raw/` |
| `release-manifest.json`、`SHA256SUMS` | 来源分组、每个包和数据文件的大小与 SHA-256 | 供校验与追溯 |

手动下载后，将所需 ZIP **解压到仓库根目录**，保留包内 `data/` 路径，不要再额外套一层文件夹。也可一键下载、自动放回原目录：

```bash
python scripts/download_release_data.py
python scripts/check_repository.py --require-data
```

只下载某一包：`--dataset course`、`--dataset reddit-2024` 或 `--dataset arctic`。下载脚本无需 pip 依赖，支持断点续传，校验包与解压文件；已有相同文件跳过，已有不同文件会要求先检查冲突，不默认覆盖。

详细清单：[manifest.json](data-2026-12-15/manifest.json)、[SHA256SUMS](data-2026-12-15/SHA256SUMS)。发布的是 2026-12-13 采集的本地快照；课程数据与参考数据没有混合，2024 子集也不是额外独立语料。

课程来源为 Reddit Ideology Database v1（CC BY 4.0），2024 来源为 BinghamtonUniversity 数据集（其数据卡声明 MIT），2025/2026 为 Arctic Shift 原始响应。原始来源、采样、版本和限制仍见各来源 manifest 及检查报告。
