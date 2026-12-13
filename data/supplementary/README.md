# Reddit 补充参考语料

本目录全部标为 **补充参考**，不属于课程指定的 Reddit Ideology Database，不与 `data/course/raw/reddit_ideology_v1/` 合并。

完整说明见[近期补充语料核验报告](../../reports/Reddit近期补充语料核验.md)，来源登记见 [source_catalog.json](source_catalog.json)。

| 来源目录 | 内容 | 使用入口 |
| --- | --- | --- |
| `binghamton_2024_election/` | 大学团队发布的 Reddit 政治对话，保留原文件与固定版本元数据 | 优先看时间筛选后的 `qualified/2024_07_to_11.parquet` 及其 manifest |
| `arctic_shift_probes/` | r/Liberal、r/Conservative 的 2025/2026 年帖子、评论取样 | `manifest.json` 记录每次请求、上限、方向和失败；这不是完整语料 |

`raw/` 是来源文件或 API 原始响应；`inspection/` 是独立检查统计；`qualified/` 是从参考原文件按明确时间规则筛选的派生子集。原文件与子集不能累加计数。

清洗或后续分析应保留 `source_id` 和 `source_role=supplementary_reference`。课程数据与参考数据分别统计、分别引用；可做带来源标注的对照。社区归属和序列化的 user/assistant 角色均不等于个人政治立场标签。
