# reddit-politics-viz

Reddit 政治倾向与话题演化可视分析，天津大学「可视语言与信息可视化」课程综合项目第 5 题。

目前已有数据采集/检查、三来源预处理、主题发现（TF-IDF + NMF）、差异词、情感、时间事件、社区关系分析和证据导出，以及接入正式导出的真实数据前端仪表盘（V1–V6）。前端默认真实课程语料页面，包含差异词云（可切换双向条形图）与时间线—文本摘录自动联动；模拟联调页保留在 `?view=mock`。原始快照可从 Release 恢复；基础处理见[预处理交付说明](reports/预处理交付说明.md)，质量改进和实验见[探索报告](reports/预处理质量与探索性分析.md)，分析接手见[交接说明](docs/analysis-handoff.md)。五人分工为采集 1 人、预处理 1 人、分析 1 人、前端 2 人。

## 快速开始

使用 Python 3.11 或 3.12，在仓库根目录运行：

```bash
git clone https://github.com/Robin-Ascholar/reddit-politics-viz.git
cd reddit-politics-viz
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/check_repository.py
```

Windows 激活虚拟环境使用 `.venv\Scripts\activate`。结构检查不下载数据；前端的独立启动说明见[前端 README](src/frontend/README.md)。

预处理在恢复所需原始文件后运行；若缺少输入会明确报错，不修改原始文件：

```bash
python -m src.preprocessing.preprocess_course --sample-per-community 500
python -m src.preprocessing.validate_processed data/processed/course/reddit_ideology_v1 --verify-inputs
python -m unittest discover -s tests -v
```

补充来源、清洗规则、输出字段和交接方法见[预处理说明](src/preprocessing/README.md)。

## 两类数据必须区分

| 类别 | 位置 | 当前内容 | 定位 |
| --- | --- | --- | --- |
| 课程指定数据 | `data/course/` | Reddit Ideology Database v1；主体 226,010 条，约 2008–2021 年 | `course_primary` |
| 自行补充参考数据 | `data/supplementary/` | 2024 年政治对话及严格时间子集；2025/2026 年同名社区取样 | `supplementary_reference` |

补充资料不冒充课程数据库，不与课程数据相加统计。2024 年的 173,471 行合格子集是对话路径，不是同等数量的独立帖子；2025/2026 年的 494 条是限定请求样本，不是完整事件数据。社区归属也不等于每个用户的政治立场。

- [数据入口与下载说明](data/README.md)
- [来源登记表](data/registry.json)
- [课程语料检查](reports/Reddit语料数据可用性检查.md)
- [近期补充资料核验](reports/Reddit近期补充语料核验.md)
- [数据交付约定](docs/data-contract.md)

## 直接下载已上传的数据

原始 JSON、Parquet 和存档样本已作为独立附件上传到 [数据 Release：data-2026-12-15](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/data-2026-12-15)，课程数据和补充数据分别打包。普通 `git clone` /「Download ZIP」只下载源码，不包含 Release 附件。

同学可以在 Release 页面手动下载对应数据包，并解压到仓库根目录；也可以只用 Python 标准库一键恢复并校验：

```bash
# 恢复全部 16 个数据文件，自动放回课程/补充数据各自的原目录
python scripts/download_release_data.py

# 也可按需只取课程数据、2024 数据或存档样本
python scripts/download_release_data.py --dataset course
python scripts/download_release_data.py --dataset reddit-2024
python scripts/download_release_data.py --dataset arctic
```

[数据包与 SHA-256 清单](data/releases/data-2026-12-15/manifest.json)记录压缩包和内部每个文件的大小、校验值与来源。上传的是 2026-12-13 已采集的快照，上传日期不会改变数据的历史时间覆盖。

原始大文件通过 Releases 分发，不进入 Git 历史；课程 Word/PDF 等附件仍按课程网页获取。以下保留从原始来源重新采集与检查的方式：

```bash
# 课程数据：去重下载约 1.96 GB
python src/collection/download_course.py
python scripts/inspect_course.py

# 补充资料：原始 2024 Parquet 约 158 MB，存档查询为限定样本
python src/collection/collect_supplementary.py
python scripts/inspect_supplementary.py
```

2024 来源固定仓库 revision 和源站 SHA-256；存档 API 会随时间变化，具体请求、采样上限、失败和时间记录保存在各自 manifest。

## 协作目录

```text
reddit-politics-viz/
├── src/
│   ├── collection/       # 数据采集
│   ├── preprocessing/    # 清洗、关联、数据标准化
│   ├── analysis/         # 主题、情感、事件和互动分析
│   └── frontend/         # 两名前端同学共同维护
├── data/
│   ├── course/           # 课程指定数据、元数据与检查统计
│   ├── supplementary/    # 独立的补充来源、元数据与检查统计
│   ├── processed/        # 按来源分开的处理结果（本地生成）
│   └── exports/          # 按来源分开的前端数据（本地生成）
├── scripts/              # 检查与复现入口
├── docs/                 # 课程要求、协作流程、数据交付约定
├── materials/course/     # 课程原始附件（本地）及来源清单
├── reports/              # 检查报告、后续分析证据与项目报告
├── slides/               # 答辩 PPT
└── video/                # 演示视频与字幕
```

协作方式见 [CONTRIBUTING.md](CONTRIBUTING.md) 和[分工说明](docs/collaboration.md)。预处理使用 Python/PyArrow；分析方案待小组确定，前端技术栈和联调入口见其目录说明。

## 课程要求

至少 3 个联动视图；主题模型或词嵌入配合对比型文本可视化；时间线与文本联动；回答 3 个必答问题和至少 1 个自提问题；提供至少 3 条有交互路径和证据的发现。详见[第 5 题与提交要求](docs/course/README.md)、[课程题库与评分标准](docs/course/topics-and-grading.md)。

截止日期：2027-01-10。课程原始语料缺少用户和回复关系，近期参考语料也存在采样与字段限制；当前不能声称三个必答问题的数据均已齐备。
