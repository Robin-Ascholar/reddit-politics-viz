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

## 导出 V4 / V5 定向前端 JSON

在仓库根目录运行 `python -X utf8 scripts/export_targeted_frontend_data.py`。脚本只读取已冻结的 A2 正式分布和 A5 正式网络表，生成 `src/frontend/public/data/sentiment_distribution.json` 与 `src/frontend/public/data/community_interaction.json`，并校验组别/计数分母、无向规范对、Jaccard 公式、支持状态和排序。字段与口径见 `reports/A6/V4_V5_定向补充交付.md`。

## 恢复 A3 完整词表

在仓库根目录运行 `python scripts/download_a3.py`，将 E3 自助法和 E5 分主题 bootstrap、总体、源平衡四份超过 5 MiB 的 CSV 恢复到 `reports/A3/` 原目录。脚本优先读取本地 Git 历史，缺少对应提交时从 GitHub 下载，逐份校验 SHA-256，保留已有文件。
