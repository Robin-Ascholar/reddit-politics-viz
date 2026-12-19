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
