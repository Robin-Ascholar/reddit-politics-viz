# 数据采集

- `download_course.py`：下载并校验课程指定 v1，输出 `data/course/raw/reddit_ideology_v1/`。
- `collect_supplementary.py`：独立下载固定版本的 2024 Reddit 政治讨论，取样验证 2025/2026 两社区存档，输出 `data/supplementary/`。

在仓库根目录执行 `python src/collection/<脚本名>.py`。两个脚本使用标准库，不启动预处理或前端。

每次新增来源先登记 `data/registry.json`；保持独立 manifest 和 `source_role`。不要从这里跨来源合并语料。质量检查入口位于 `scripts/`。
