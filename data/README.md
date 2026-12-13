# 数据入口

课程指定语料与自行补充的 Reddit 资料分开保存、分别统计。

| 类别 | 目录 | 说明 |
| --- | --- | --- |
| 课程指定 | [course/](course/README.md) | `course_primary`，指定数据库的原始文件、元数据和检查结果 |
| 补充参考 | [supplementary/](supplementary/README.md) | `supplementary_reference`，2024 政治讨论与 2025/2026 存档取样 |
| 处理结果 | [processed/](processed/README.md) | 后续预处理输出，继续分来源保存 |
| 前端导出 | [exports/](exports/README.md) | 后续图表所需聚合文件，继续分来源保存 |

来源索引是 [registry.json](registry.json)。每个目录中的 manifest 记录来源、版本/请求条件、文件大小和校验信息。原始大文件与下载生成的示例不会提交到 Git；克隆仓库后通过脚本恢复，不能把文件暂未下载当成不存在相应数据。

## 下载与检查

在项目根目录运行：

```bash
python src/collection/download_course.py
python scripts/inspect_course.py
python src/collection/collect_supplementary.py
python scripts/inspect_supplementary.py
```

下载脚本使用 Python 标准库，补充 Parquet 的检查与子集导出需要 `requirements.txt`。每个来源只运行所需的命令。

[数据交付约定](../docs/data-contract.md)规定来源身份、计数单位、时间和处理产物。已有结论见[课程语料检查](../reports/Reddit语料数据可用性检查.md)、[近期参考资料核验](../reports/Reddit近期补充语料核验.md)。
