# 数据交付约定

本文件约定后续预处理、分析和前端的交接方式，当前尚未实现这些处理管线。

## 来源身份

`data/registry.json` 是来源索引。每个来源有稳定的 `source_id`、`source_role`、`platform`、来源 URL 和独立 manifest。

- `course_primary`：课程指定的 Reddit Ideology Database v1。
- `supplementary_reference`：自行补充的 Reddit 资料，仅作独立参考或明确标注来源的对照。

派生子集保留父来源和过滤规则；不把原文件与子集相加。默认不跨这两类来源合并数据。若后续做对照，每条输出仍保留来源字段，并分别统计。

## 处理结果与前端导出

处理结果放到 `data/processed/course/` 或 `data/processed/supplementary/`；前端导出放到对应的 `data/exports/` 子目录。每个数据包应有 `manifest.json`，至少记录：

| 字段 | 约定 |
| --- | --- |
| `source_id` | 必须能追溯到来源登记表；派生产物另记父来源 |
| `source_role` | `course_primary` 或 `supplementary_reference` |
| `platform` | `Reddit` |
| `record_type` | 区分 `article`、`post`、`comment`、`conversation_path`，不混用数量 |
| `parent_manifests` | 输入来源/处理步骤的 manifest 路径 |
| `time_range_utc` | 实际覆盖范围、统计时区和前后窗口边界 |
| `sampling` | 全量/抽样、抽样方向与上限、过滤及去重规则 |
| `record_count` | 明确单位；聚合导出同时说明分母 |
| `artifacts` | 文件路径、大小和 SHA-256 |
| `limitations` | 缺失字段、截断、采样偏差和不支持的推断 |

明细记录建议统一 `source_id`、`source_role`、`record_type`、`record_id`、`subreddit`、`created_utc`、`text`、`text_kind`。时间为 UTC 秒；缺失值保持缺失，不补造时间或身份。

有原生 Reddit ID 时保留它及原始 `parent_id`、`link_id`。没有 ID 的来源只能另加明确命名的指纹代理，不能把它伪装成原生 ID。新闻正文、帖子正文、评论正文、序列化对话要通过 `text_kind` 或表结构区分。

## 指标与图表交接

分析同学为每个指标给出单位、聚合粒度、筛选口径和数据来源。群体标签说明是社区级分组还是用户级推断；跨社区参与不自动等于跨政治倾向回复。

前端共享数据状态实现至少 3 个视图联动。所有视图使用同一份筛选和指标定义；导出仍保留来源标识。字段调整先同步本文件和使用方，再改生产代码。
