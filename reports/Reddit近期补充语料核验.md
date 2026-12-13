# 2021 年之后的 Reddit 补充参考语料

核验日期：2026-12-13。仅收集 Reddit 平台相关数据，均标为 `supplementary_reference`，不是课程指定的 Reddit Ideology Database，也未与指定语料合并。

本次验证的是平台、政治讨论主题、实际时间和字段可用性；补充来源的采样、社区与标签口径不等同于指定数据库，不能把它们称为课程原始数据。

## 与课程指定语料分开保存

| 类别 | 目录 | 状态 |
| --- | --- | --- |
| 课程指定语料 | `data/course/raw/reddit_ideology_v1/` | 原文件保持原样，226,010 条主体记录 |
| 2024 大选补充语料 | `data/supplementary/binghamton_2024_election/` | 已完整下载原始 Parquet，另导出时间合格子集 |
| 2025/2026 存档参考样本 | `data/supplementary/arctic_shift_probes/` | 已做限定数量、限定窗口的真实请求验证 |

各来源使用独立目录、manifest、统计与 source_id。任何表或后续系统若同时展示，必须显式保留来源标签并分别统计；本次没有生成跨来源合并数据。

## 参考来源 A：2024 年政治讨论

发布者：[BinghamtonUniversity / 2024-election-subreddit-threads-173k](https://huggingface.co/datasets/BinghamtonUniversity/2024-election-subreddit-threads-173k)。原始文件约 157.9 MB，已按仓库固定 revision 下载，并通过仓库 LFS SHA-256 校验。数据卡声明来自 23 个 Reddit 社区；本地扫描也得到 23 个社区。数据卡声明 MIT，原卡保存在源目录。

- 原文件：**173,713 行对话路径**，包含 **819,746 次消息出现**。同一帖子或消息可能在多条路径重复出现，不能当作这么多独立帖子。
- 按社区、作者、时间、文本作指纹代理去重后，消息为 **421,996**；按帖子作者、时间、标题估算的帖子指纹为 **17,309**。这些是代理计数，原数据没有原生帖子/评论 ID。
- 原文件实际消息时间：`2017-02-20T02:13:01+00:00` 至 `2024-11-08T03:29:39+00:00`。
- 名称虽写 2024，扫描仍发现 **162 次消息出现**的时间戳早于 2022 年。因此不能直接认定原文件所有内容都是 2021 年之后。

### 已导出的严格时间子集

筛选条件：每条对话的帖子时间、所有消息时间都必须存在，并全部位于 **2024-07-01 00:00:00 UTC 至 2024-12-01 00:00:00 UTC（不含上界）**。保留原列及值，不拼接其他来源。

- 保留 **173,471 行对话**、**818,542 次消息出现**；排除 **242 行**。
- 实际时间范围：`2024-07-01T02:17:35+00:00` 至 `2024-11-08T03:29:39+00:00`。
- `data/supplementary/binghamton_2024_election/qualified/2024_07_to_11.parquet`（运行对应检查脚本后生成）
- [子集规则、来源、数量和 SHA-256](../data/supplementary/binghamton_2024_election/qualified/manifest.json)

### 适用范围与限制

| 必答方向 | 可提供的参考 | 仍缺少什么 |
| --- | --- | --- |
| 群体用词和情感 | 近期政治社区的实际讨论文本、作者、时间及分数 | 需确定比较社区和政治倾向的操作定义；社区不等于每个人的立场 |
| 事件前后变化 | 2024 年中后期的讨论记录 | 11 月 5 日选举后的记录仅延续至 11 月 8 日，不能做完整前后 30 天比较；也不是完整活动普查 |
| 跨社区参与和互动 | 作者字符串可用于探索跨社区参与 | 没有原生 id、parent_id、link_id，不能据此声称精确恢复回复网络；路径的原始采样过程也需进一步查证 |

包含 r/Conservative、r/democrats、r/republican、r/neoliberal 等，但**没有 r/Liberal**；不能直接替代指定数据库的同名两社区比较。`role=user/assistant` 是序列化格式标签，不能当作政治阵营、身份或 AI 生成判据。

话题和群体分布不均衡，完整社区数量表见 [community_counts.csv](../data/supplementary/binghamton_2024_election/inspection/community_counts.csv)。

## 参考来源 B：2025/2026 年同名社区存档

来源：[Arctic Shift 项目](https://github.com/ArthurHeitmann/arctic_shift)、[API 文档](https://github.com/ArthurHeitmann/arctic_shift/blob/master/api/README.md)。实际请求只选 r/Liberal、r/Conservative，与指定语料的来源社区名称对应。

共 **8 个成功请求**（包括空结果），保存 **494 条记录出现**；另有 **3 个请求超时失败**，均保留错误记录。失败不表示该时间段没有数据。

| 查询样本 | 类型 | 返回数 | 实际最早时间（UTC） | 实际最晚时间（UTC） |
| --- | --- | ---: | --- | --- |
| 2025-01-01 r/Liberal | posts | 100 | 2025-01-01T01:28:01+00:00 | 2025-01-08T00:32:26+00:00 |
| 2025-01-01 r/Liberal | comments | 25 | 2025-01-01T21:06:58+00:00 | 2025-01-01T23:59:05+00:00 |
| 2025-01-01 r/Conservative | posts | 100 | 2025-01-01T00:06:48+00:00 | 2025-01-01T16:41:44+00:00 |
| 2025-01-01 r/Conservative | comments | 100 | 2025-01-01T00:00:05+00:00 | 2025-01-01T00:39:00+00:00 |
| 2026-10-01 r/Liberal | posts | 0 | 无返回记录 | 无返回记录 |
| 2026-10-01 r/Liberal | comments | 44 | 2026-10-01T21:35:58+00:00 | 2026-10-30T17:06:37+00:00 |
| 2026-10-01 r/Conservative | posts | 25 | 2026-10-01T15:42:40+00:00 | 2026-10-01T23:40:32+00:00 |
| 2026-10-01 r/Conservative | comments | 100 | 2026-10-01T00:00:34+00:00 | 2026-10-01T01:13:12+00:00 |

请求一般取时间窗口中最早 100 条；部分超时请求另做首日最多 25 条的降序验证，实际参数和采样方向逐项写在 manifest 中。样本不能代表整个时间段，也不能据返回数量比较两个社区的真实活跃度。

对返回记录逐条检查：时间均在请求窗口内、均晚于 2021 年、社区均与请求相符。评论样本实际含 `id`、`author`、`created_utc`、`body`、`parent_id`、`link_id`；帖子样本含 `id`、`author`、`created_utc`、`title`、`selftext` 等。

这说明近期 Reddit 帖子与评论确实可取得，也有补充互动关系字段的途径。但当前仅完成取样验证，尚未采集完整事件窗口或补齐父节点，不能声称第三个必答问题的数据已经齐备。

## 入口与复现

- [补充来源登记表](../data/supplementary/source_catalog.json)
- [2024 原文件下载清单](../data/supplementary/binghamton_2024_election/manifest.json)
- [2024 全量检查统计](../data/supplementary/binghamton_2024_election/inspection/summary.json)
- [2025/2026 样本请求与错误记录](../data/supplementary/arctic_shift_probes/manifest.json)
- [2025/2026 样本字段检查](../data/supplementary/arctic_shift_probes/inspection/summary.json)

在 `reddit-politics-viz/` 运行；下载使用 Python 标准库，Parquet 检查与导出依赖 pyarrow：

```bash
python src/collection/collect_supplementary.py
python scripts/inspect_supplementary.py
```
