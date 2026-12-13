# 课程指定语料

来源：[Reddit Ideology Database v1](https://data.mendeley.com/datasets/2tdr9sjd83/1)，DOI `10.17632/2tdr9sjd83.1`，作者 Kamalakkannan Ravi、Adan Vela，CC BY 4.0。

此来源标记为 `course_primary`，与相邻的 `data/supplementary/` 分开。

- `raw/reddit_ideology_v1/`：来源元数据与[下载清单](raw/reddit_ideology_v1/manifest.json)。下载后出现 `all_articles/`、`class_balanced/`、`annotated/`，每个包含两社区原始 JSON。
- `inspection/reddit_ideology_v1/`：[检查统计](inspection/reddit_ideology_v1/summary.json)、逐日/逐月数量和本地生成的截断示例。

原始版为 226,010 条，平衡版 45,108 条，标注版 4,000 条，三版不能相加。原始版与平衡版的 Liberal 文件相同；本地通过硬链接共享内容，不要原地修改。

在仓库根目录运行：

```bash
python src/collection/download_course.py
python scripts/inspect_course.py
```

主体语料约 2008–2021 年，实际字段与时间见[检查报告](../../reports/Reddit语料数据可用性检查.md)。原始文件保留原样，清洗产物另存 `data/processed/course/`。
