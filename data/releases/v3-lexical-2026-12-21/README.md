# V3 完整交付下载

本次主题标注与词汇统计的代码、小型结果和报告已提交至 `preprocess/data-pipeline`。大型计数缓存通过同仓库的 [v3-lexical-2026-12-21 Release](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/v3-lexical-2026-12-21) 提供；普通 `git clone/pull` 不会自动下载附件。

| 附件 | 大小 | 内容 |
| --- | ---: | --- |
| [V3 源码与聚合交付包](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/v3-lexical-2026-12-21/v3-lexical-trial-2026-12-21.zip) | 152,214 字节 | 聚合 JSON/CSV、代码、配置、测试、报告和图表 |
| [V3 全部计数与诊断](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/v3-lexical-2026-12-21/v3-lexical-full-counts-2026-12-21.zip) | 39,601,742 字节 | 完整计数 Parquet、全部评分 CSV、成员清单、质量与最高贡献上下文、封顶压力测试 |
| [标注文件及依据、备份](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/v3-lexical-2026-12-21/topic-annotation-ai-assisted-2026-12-21.zip) | 894,571 字节 | 原始 A、AI 辅助填写的 B、主题表、说明、逐行依据与原始空白 B |

来源代码提交记录在 [manifest.json](manifest.json) 中；各附件的大小、SHA-256 和下载地址也以该清单为准。下载所需 ZIP 与 [SHA256SUMS](SHA256SUMS) 后，在下载目录运行：

```bash
sha256sum -c SHA256SUMS --ignore-missing
```

每个 ZIP 还包含 `bundle_manifest.json`，记录包内每个文件的大小及 SHA-256。完整计数包保留 `data/processed/lexical/` 路径；在同版本仓库中恢复对应目录后，可运行：

```bash
python -m src.analysis.verify_lexical
```

交付源码与计数仍为试算版本，先验、停用词和最终比较范围待分析组确认；B 为 AI 辅助初稿，不充当独立人工一致性证据。具体字段及复现说明见 [V3 交接](../../../docs/v3-lexical-handoff.md)。

此前三个模型输入大文件继续在 [preprocess-2026-12-20-v1.2](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/preprocess-2026-12-20-v1.2) 下载，已重新核对远端大小与校验值；原始来源快照在 [data-2026-12-15](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/data-2026-12-15)。本次不重复上传相同模型输入 ZIP。

2026-12-21 补充：A 的 300 条 AI 辅助标注已完成，[当前标注目录](../../../主题发现人工标注交付包/README.md)提供 A.csv 及逐行依据。新增的 [A300 + B60 完整交付 ZIP](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/download/v3-lexical-2026-12-21/topic-annotation-A300-B60-ai-assisted-2026-12-21.zip) 大小为 797,370 字节，SHA-256 为 `a54ca5a85c5237351081154cecd4cd2eda6ca3e46d18441951bd5b044e63544b`，包内含独立校验清单。原 `manifest.json`、`SHA256SUMS` 及上表附件仍记录此前版本，不包含这份新增附件。A、B 均为同一 AI 助手分次辅助标注，仍需学生复核，不能作为两位独立人工标注者的一致性证据。
