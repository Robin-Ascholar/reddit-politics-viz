# 数据预处理：运行与交接

提供课程新闻正文、2024 对话路径、Arctic Shift 存档样本三条离线管线。来源保持独立，原始文件只读，不计算主题、情感或个人政治倾向。模型与可视化指标由分析模块继续实现。

## 1. 先恢复输入

GitHub 保存脚本、元数据、manifest 和聚合统计，不包含原始大文件。报告里“已下载”描述采集时的状态，不表示新克隆的工作区已拥有这些文件。原始数据可由采集同学传输，或者用已有下载脚本恢复。403 表示源站拒绝本次 HTTP 请求，不表示 GitHub 仓库损坏；这时可先向采集同学取得文件，不改写 manifest 来跳过校验。

所有命令从仓库根目录运行，使用 Python 3.11/3.12 和根目录 requirements.txt：

```bash
source .venv/bin/activate
python src/collection/download_course.py
# 如需补充来源：
python src/collection/collect_supplementary.py
```

第一版课程管线只需要 `data/course/raw/reddit_ideology_v1/all_articles/Conservative.json` 与 `Liberal.json`，不读取平衡版和人工标注版。下载脚本默认下载三版；传输两份原始版后即可运行课程预处理。必须与现有 manifest 的大小、SHA-256 一致。

2024 管线优先读取 `qualified/2024_07_to_11.parquet`；该文件不存在时读取原始 Parquet，并在本管线内执行相同的严格时间过滤。因此无需为此单独重新运行会覆盖旧检查报告的 inspect_supplementary.py。

## 2. 运行

```bash
# 课程：完整保留来源记录，并额外抽取每社区最多 500 条文本合格记录
python -m src.preprocessing.preprocess_course --sample-per-community 500 --seed 42
python -m src.preprocessing.validate_processed data/processed/course/reddit_ideology_v1 --verify-inputs
python -m src.preprocessing.report_quality data/processed/course/reddit_ideology_v1 --output reports/课程预处理质量报告.md

# 2024：从合格路径构建去重消息和路径关联
python -m src.preprocessing.preprocess_supplementary --source binghamton
python -m src.preprocessing.validate_processed data/processed/supplementary/binghamton_2024_election --verify-inputs
python -m src.preprocessing.report_quality data/processed/supplementary/binghamton_2024_election --output reports/2024补充预处理质量报告.md

# 2025/2026：仅处理 manifest 标记成功的请求，保留失败状态
python -m src.preprocessing.preprocess_supplementary --source arctic
python -m src.preprocessing.validate_processed data/processed/supplementary/arctic_shift_probes --verify-inputs
```

这些是模块入口，使用 `python -m`，不是直接执行文件路径。已有输出时默认拒绝覆盖；确认需要重跑后，在对应预处理命令末尾加 `--overwrite`。输入缺失、校验不符、计数不符会报错，不生成伪造结果。新结果先写临时目录，通过校验后才替换旧包；失败不会替换旧包。

参数：`--min-words` 默认 1，`--max-words` 默认 100000；词数是空白分词数量，不是模型 token。超长正文默认只标记且完整保留；需要排除其文本分析资格时显式加 `--exclude-long-text`。`--min-words` 也只影响文本资格。时间有效范围为 UTC 秒 `[1990-01-01, 2100-01-01)`，不会猜测毫秒、时区或缺失时间。每次参数都写入 manifest。参数不同应重新生成并检查质量报告。

## 3. 输出及计数单位

课程包：`data/processed/course/reddit_ideology_v1/`。

| 文件 | 单位和作用 |
| --- | --- |
| `records.parquet` | 每条原始来源记录一行，包括空正文和异常值记录；绝不按正文跨社区删行 |
| `documents.parquet` | 每个非空、非删除占位的清洗正文指纹一行；通过 document_id 关联 records |
| `text_sample.parquet` | 可选的来源记录样本；不用于全量活动统计，不是独立增加的数据 |
| `daily_counts.csv` | 按社区、记录类型和 UTC 日期统计全部有效时间记录及其中的文本合格数 |
| `manifest.json` | 来源、输入及其校验值、父 manifest、参数、输出校验值与限制 |
| `quality_report.json` | 主记录计数、质量标记、社区计数、每张表行数及专项计数 |

两份不同社区/时间的记录可以指向同一 document_id。模型可以每个正文只计算一次，再把结果关联回记录；社区比较仍按各社区实际记录聚合。使用记录时按任务筛选 `is_text_eligible` 和/或 `is_time_eligible`，不要全局删除不满足两者之一的记录。所有无时间记录都不进入 daily_counts；每日无行不意味着已证实整个 Reddit 无活动。

2024 包：`data/processed/supplementary/binghamton_2024_election/`。

| 文件 | 单位和作用 |
| --- | --- |
| `messages.parquet` | 社区、原始作者、原始时间、精确原文组成的消息指纹代理，每个代理一行 |
| `documents.parquet` | 清洗正文指纹；与消息身份指纹不同 |
| `paths.parquet` | 每条合格序列化路径一行，保留原始位置及帖子代理 |
| `path_messages.parquet` | 每次消息出现一行，包含路径、位置、序列化角色及该次元数据 |
| `posts.parquet` | 社区、作者、时间、标题组成的帖子元数据代理；不当作新增消息计数 |

完整路径的帖子及全部消息时间都必须在 `[2024-07-01, 2024-12-01)`。保留路径数、消息出现数必须匹配已登记合格子集；去重消息数从实际输入重新计算，不复用原文件的 421996。相同消息指纹的元数据冲突计入报告，主表保留首次元数据，每次出现保留自己的元数据。缺失/占位作者可能造成代理误合并，不能称为真实消息唯一数。`user/assistant` 只保存为 serialization_role，不推断政治阵营、AI 身份、帖子/评论类别或回复方向。

存档包：`data/processed/supplementary/arctic_shift_probes/`。

| 文件 | 单位和作用 |
| --- | --- |
| `records.parquet` | 来源 ID + 带 t1_/t3_ 类型的原生 ID 去重；无合法 ID 时使用来源行代理 |
| `record_occurrences.parquet` | 每次查询返回的记录出现；保留抽样说明和完整原始元数据 |
| `comment_relations.parquet` | 每条唯一评论的父节点解析状态，不是全部都成功解析的边表 |

帖子正文由非删除占位的标题和 selftext 组合，空 selftext 不会使有效链接帖标题丢失。评论文本来自 body。保留 parent_id/link_id 原值；无类型前缀的 parent_id 不猜测类型，未取得的父节点保持 unresolved。只有 parent_resolved 为真、双方 author 有效时，才具备构建可解析作者回复关系的基础；deleted/removed 作者都转为 null。跨社区发言与跨政治倾向回复不是同一指标。记录较早的分数是快照，不是最终票数。

## 4. 主记录字段

| 字段 | 类型/含义 |
| --- | --- |
| source_id/source_role/platform | 固定来源身份；不混入其他来源 |
| record_type/text_kind | article/external_news_article；message/serialized_message；post/post_title_and_selftext；comment/comment_body |
| record_id/id_kind/native_id | 记录身份、身份方法、原生 ID 或 null；课程代理基于输入路径、SHA-256、零起始行号 |
| source_file/source_sha256/source_row | 原文件、校验值、零起始记录位置；2024 指路径行号，消息位置另存关联表 |
| subreddit/created_utc/date_utc | 小写社区；nullable int64 UTC 秒；UTC 日历日期 |
| text_raw/text/document_id/word_count | 原文、清洗文本、正文指纹、空白分词数；无原生 ID 时正文指纹也不是 Reddit ID |
| author_raw/author | 原作者及规范化作者，小写；无作者、删除占位保持 null |
| num_upvotes/num_comments/score | nullable int64；0 与负分保留，列表/小数/布尔值不会猜测转换 |
| quality_flags | 可重叠的质量标记，不能相加当作删除数 |
| is_text_eligible/is_time_eligible | 分别表示文本与时间的可用性 |
| metadata_json | 原始附属字段；课程不再复制 articles，2024 消息保留原 metadata，存档保留原始整条记录 |

正文指纹基于 source_id、text_kind、清洗后的区分大小写文本。清洗做 Unicode NFC、检测到块级 HTML 时提取可见文本、HTML 实体解码、控制字符与空白规范化。大小写、标点、否定词保留。不默认删除所有 URL、政治词、人名、停用词，不做词干化、语言过滤或缺乏样本依据的网页模板删除。原文始终可回溯。

## 5. 与分析、前端交接

分析同学先取文本合格数据，模型结果通过 document_id 关联回来源记录。先选定比较社区、抽样/归一化分母和时间窗口，再做主题与情感。课程原始版、平衡版、标注版不能相加；新闻分享文本不能写成用户评论情感。

前端目前的 `src/frontend/src/services/data.ts` 只读取 mock 数据。本管线交付的是 Parquet，不替换前端 loader。真实导出需要由分析/前端共同完成：record_id 映射 docId，subreddit 映射 communityId，date_utc 映射 date；created_utc、source_id、source_role、record_type、text_kind 和 text 保留。topicId/sentiment 暂缺就保持 null，group 由分析定义。word_count 不能冒充前端 tokenCount；按实际分词器另算。2024 的 message 类型需先协商前端类型扩展，不能强行写为 comment。未解析父节点不能导出为真实 interactions。

## 6. 验证与提交

```bash
python -m unittest discover -s tests -v
python scripts/check_repository.py
```

测试全部使用小型合成数据，覆盖共享内容保留、异常类型、时间边界、对话重复、原生 ID 类型、删除作者、父节点缺失、可重复抽样、损坏输入/输出及失败不覆盖旧包。CI 不下载真实大语料。生成包在发布前自动验证输出哈希、schema、行数、正文关联、每日汇总、路径位置、父节点解析及质量统计；`--verify-inputs` 额外复核原始文件与父 manifest。

提交脚本、测试、接口说明及聚合质量报告；原始语料、处理后 Parquet 和本地 manifest 不提交。当前实际验证范围见[预处理交付说明](../../reports/预处理交付说明.md)。其他来源缺少输入不应阻止独立运行已经具备输入的来源。
