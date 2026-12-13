# Reddit 语料下载与数据可用性检查

检查日期：2026-12-13。对课程指定的 **v1** 数据逐条扫描，未进行文本清洗、主题建模或情感分析。

**结论：前两个必答问题在总体规模和候选事件样本量上有数据基础；第三个问题缺少用户与互动关系，无法仅凭这份语料完成。** 第一个问题的同话题样本充足性，还需清洗和话题划分后确认。

来源：[Reddit Ideology Database v1](https://data.mendeley.com/datasets/2tdr9sjd83/1)，DOI `10.17632/2tdr9sjd83.1`，作者 Kamalakkannan Ravi、Adan Vela，许可 CC BY 4.0。

## 已下载的规模

| 版本 | Liberal 记录数 | Conservative 记录数 | 合计 | 用途 |
| --- | ---: | ---: | ---: | --- |
| 原始版 | 22,554 | 203,456 | 226,010 | 主体语料及时间分析 |
| 类别平衡版 | 22,554 | 22,554 | 45,108 | 比较或开发时的现成子集 |
| 人工标注版 | 2,000 | 2,000 | 4,000 | 仅含 id、text、new_label；标注意义需另核对 |

三版存在抽样与派生关系，不能把记录数相加当成独立语料。两版的 Liberal 文件字节完全一致，保存为两个路径但共用同一份磁盘内容。

原始版共 **226,010 条**，Conservative 约为 Liberal 的 **9.02 倍**；直接比较词频、主题数或活跃度前需处理组间规模差异。

六个源文件均已下载并通过源站 SHA-256 校验；去除相同文件后的下载量为 **1.955 GB**（十进制）。

## 原始版的字段与时间覆盖

| 社区 | 最早时间（UTC） | 最晚时间（UTC） | 有效时间戳 | 非空正文 | ≥100 空白分词的正文 |
| --- | --- | --- | ---: | ---: | ---: |
| Liberal | 2009-05-02T19:53:22+00:00 | 2021-08-06T16:34:00+00:00 | 22,554 | 22,554 | 22,523 |
| Conservative | 2008-02-04T19:51:25+00:00 | 2021-08-10T07:38:38+00:00 | 203,456 | 203,400 | 202,944 |

原始版全量扫描得到的字段：

- Conservative：`urls`、`articles`、`created_utc`、`num_upvotes`、`num_comments`、`flair`、`url_domain`、`Frequency`、`totalwords`。
- Liberal：`urls`、`articles`、`created_utc`、`num_upvotes`、`num_comments`、`flair`、`url_domain`、`Frequency`、`totalwords`。

`articles` 是外链新闻正文，`urls` 是新闻网址，`created_utc` 是数据提供的时间字段，`num_upvotes` / `num_comments` 是计数。`Frequency` 的定义需核对作者说明，不能自行解释为互动次数。

正文有极短记录和异常长记录，非空不代表可直接用于分析；空白分词数仅用于描述规模，并非清洗后的有效词数。

## 候选事件前后的实际记录数

下表按 UTC 日历日统计，事发日前 30 天与后 30 天均不包含事发当天。这是时间覆盖检查，并不表示窗口内所有文章都讨论该事件。

| 候选事件 | 社区 | 前 30 天 | 当天 | 后 30 天 |
| --- | --- | ---: | ---: | ---: |
| 2016 年美国总统选举（2016-11-08） | Liberal | 298 | 8 | 328 |
| 2016 年美国总统选举（2016-11-08） | Conservative | 1,153 | 44 | 1,575 |
| 2020 年美国总统选举（2020-11-03） | Liberal | 163 | 3 | 140 |
| 2020 年美国总统选举（2020-11-03） | Conservative | 5,173 | 191 | 5,814 |
| 2021 年美国国会山事件（2021-01-06） | Liberal | 148 | 10 | 340 |
| 2021 年美国国会山事件（2021-01-06） | Conservative | 4,979 | 170 | 5,759 |

## 对三个必答问题的判断

| 必答问题 | 数据量与字段判断 | 能支持的范围 |
| --- | --- | --- |
| 同话题下群体用词和情感差异 | 总体文章量足够开展分析；话题内数量待验证 | 可比较两个来源社区分享的新闻文本，不能直接当成用户评论或个人政治立场 |
| 2–3 个重大事件前后的话题与活跃度 | 时间字段存在，候选事件前后都有数据，详见上表 | 可分析语料内新闻分享记录的时间变化；这不是全站活动普查，平衡版不能直接代表真实发帖量 |
| 跨倾向互动最多的用户或社区及其话题 | 无作者标识、帖子/评论 ID、父回复关系或实际评论文本 | 评论数量不能还原谁回复谁，也不能识别跨社区用户；仅这份语料不足以完成该题 |

这里的 Liberal / Conservative 是文件对应的来源社区，不是逐个用户经过验证的政治倾向标签。

## 交给预处理同学的检查点

- 保留原始文件不变，从原始版另做清洗；先处理空正文、抓取噪声、异常长文和重复文章。
- 原始版组间规模差异较大。主题/用词比较与活跃度分析需要各自明确抽样和归一化口径。
- 先核验时间字段的具体语义与语料收集口径；事件窗口内需再筛选相关话题。
- `num_upvotes` 等字段存在类型不一致的可能，完整类型计数见 summary.json。
- 第三个问题的数据缺口已经确认，本次未补采其他来源。

## 文件入口与复现

- [下载清单与 SHA-256](../data/course/raw/reddit_ideology_v1/manifest.json)
- [完整检查统计](../data/course/inspection/reddit_ideology_v1/summary.json)
- [逐月数量](../data/course/inspection/reddit_ideology_v1/monthly_counts.csv)
- [逐日数量](../data/course/inspection/reddit_ideology_v1/daily_counts.csv)
- `data/course/inspection/reddit_ideology_v1/sample_records_truncated.json`（运行对应检查脚本后生成）

在 `reddit-politics-viz/` 目录运行：

```bash
python src/collection/download_course.py
python scripts/inspect_course.py
```
