# V1 / V2 / V6 前端静态数据交付：A4 非 test + A6 证据与分片索引

本次把 A4 已冻结的活动量、主题时序、事件统计，以及 A6 代表性证据和完整非 test 索引，封装成 Vite 静态服务可直接读取的 JSON/JSON.gz。**导出只做类型转换、空值映射、必要元数据和字节封装，不重算 A4/A6 的统计量，不改前端组件。**

数据契约仍为 A6 v1.0（`A6-export-1.0`）。V1/V2 的交互统计统一使用 A4 非 test；A1 E6 只保留为含 test 的冻结基准；A5 仍是独立补充层。

## 1. 可直接 fetch 的文件

下表路径相对于前端发布根（Vite 的 `public/`；部署后是 `BASE_URL + "data/..."`）。

| 用途 | 前端文件 | 规模 | 顶层结构 |
|---|---|---|---:|---|
| V1 活动量 | [a4_activity.json](../../src/frontend/public/data/a4_activity.json) | 10,418 条 | `{meta, records}` |
| V2 主题时序 | [a4_topic_series.json](../../src/frontend/public/data/a4_topic_series.json) | 5,486 条 | `{meta, records}` |
| V1/V2 事件统计 | [a4_event_stats.json](../../src/frontend/public/data/a4_event_stats.json) | 13 事件 / 56 窗口 / 182 主题变化 | `{meta, events, windows, topic_changes}` |
| V6 代表性证据 | [a6_evidence.json](../../src/frontend/public/data/a6_evidence.json) | 1,222 条 | `{meta, records}` |
| V6 完整非 test 分片索引清单 | [a6_share_index_manifest.json](../../src/frontend/public/data/a6_share_index_manifest.json) | 104 个分片 / 220,162 行 × 49 列 | `{meta, shards}` |

读取示例（现有 Vite 的 `base` 为 `./`）：

```ts
const base = import.meta.env.BASE_URL;

async function getJson(path: string) {
  const response = await fetch(base + path);
  if (!response.ok) throw new Error(`数据加载失败: ${response.status} ${path}`);
  return response.json();
}

const activity = await getJson("data/a4_activity.json");
const topicSeries = await getJson("data/a4_topic_series.json");
const eventStats = await getJson("data/a4_event_stats.json");
const evidence = await getJson("data/a6_evidence.json");
const manifest = await getJson("data/a6_share_index_manifest.json");
```

四条普通 JSON 都保存 A4/A6 的原始 snake_case 字段名。CSV 空单元格变为 JSON `null`，布尔值变为 JSON `true/false`，计数为整数，份额/区间/百分比为数值。`meta.field_types` 给出字段类型，`meta.status_rules` 原样保留 A6 状态显示规则。

普通 JSON 采用可读缩进；为了控制体积，索引分片使用紧凑 JSON + gzip，见第 5 节。

## 2. V1：A4 活动量

来源：[A4_时间序列_活动量.csv](../../reports/A4/E6_正式分析与交付/A4_时间序列_活动量.csv)。`records` 每条是 `grain × period × g`，覆盖：

- `grain`：`day / week / month / quarter`；
- `g`：`C`（conservative）/ `L`（liberal）；
- 计数字段：`n_shares`、`n_bodies`、`n_sources`、`n_valid_sentiment`；
- 时间字段：`period`、`period_start`、`period_end`。时间统一为**分享 UTC 时间**，区间为半开 `[period_start, period_end)`，排序用 `period_start`；
- 状态/变化字段：`status`、`rel_change_prev_pct`、`rel_change_allowed`。

原始状态分布为：`insufficient` 6,705 条、`exploratory` 2,483 条、`event_ok` 474 条、`primary` 756 条。状态含义和允许/禁止的措辞在 `meta.status_rules`。

### 零分母与低支持

- `rel_change_allowed=false` 共 9,195 条，此时 `rel_change_prev_pct` 必须是 `null`。页面显示“**不可计算**”，不能写成 `0%`、`Infinity` 或留成看起来像 0 的默认值。
- 相对变化只在上一相邻同粒度周期存在、其 `n_shares >= 100` 且当前 `n_shares > 0` 时允许。`meta.relative_change` 保存该规则。
- 零分享周期仍有 768 条，原始计数为 0，`status` 为低支持；计数可以保留，但不能用“活动量为 0”替代“证据不足”的提示。
- `content_time_valid=false`：正文内容时间有效性审计未通过。V1 仅表示分享活动量，不等同于公众意见强度，也不支持因果结论。
- `meta.a1_e6_baseline.included_in_this_file=false`；本文件不含 A1 E6 数据。

## 3. V2：A4 主题时序

来源：[A4_时间序列_主题.csv](../../reports/A4/E6_正式分析与交付/A4_时间序列_主题.csv)。共 `month/quarter × C/L × 13 主题` 的 5,486 条。

每条字段：`grain`、`period`、`period_start`、`period_end`、`g`、`topic_id`、`topic_label`、`share`、`ci_low`、`ci_high`、`n_shares`、`n_topic_hits`、`status`、`topic_support`。

- `share` 是该组该格 **Σ主题权重 / Σretained_weight** 的连续权重份额，0–1 小数；它不是未加权文章比例，也不是 M6 二值命中率。乘 100 再显示为百分比。
- `n_topic_hits` 是该格中 M6 离散标签含该主题的分享数；`topic_support=ok` 当且仅当 `n_topic_hits >= 30`。
- `status` 四级按组内 `n_shares` 门槛显示；`topic_support` 反映该主题的命中支持量，两者不是同一个状态字段。

### 必须保留区分的三种“0/空”

| 数据状态 | JSON 表现 | 前端必须显示 |
|---|---|---|
| 整组该期无分享，零分母 | `n_shares=0`、`share=null`、`ci_low=null`、`ci_high=null`；共 234 条 | “暂无数据 / 分母为 0”，不能补 0 份额 |
| 有分享但低主题命中 | `topic_support="low_topic_hits"`，`share` 保留原始值；其中 73 条 `n_topic_hits=0` 时原始 `share=0` | “低主题命中 / 低支持”，**不把原始 `0` 画成 0% 的有效份额估计** |
| 有效支持但份额低 | `topic_support` 与 `status` 均按源表保留 | 按正常值显示，并保留对应状态 |

`ci_low/ci_high` 在 `status=insufficient` 的 780 条上为 `null`；其余支持单元有区间。有区间的单元仍须带原始 `status`，不能把低支持点估计升级为稳健结论。

`meta.share_denominator`、`meta.topic_support_rules`、`meta.uncertainty` 和 `meta.a1_e6_baseline` 记录了完整口径。**A1 E6 的季度份额含 test，只是冻结基准，未混入本文件；不得把两者拼成一条序列，也不得拿 A1 E6 的份额替代 A4 非 test 交互结果。**

## 4. V1 / V2：A4 事件统计

来源三表分别写入 `events`、`windows`、`topic_changes`，各表字段与源 CSV 逐列对应：

- `events`：13 个事件，字段含 `event_id/label/kind/role/primary/background/source_ref/content_time_valid/covid_background/overlap_primary_28d`。其中 6 个 primary、1 个 background、6 个 alternate。
- `windows`：56 行 = 7 个事件（6 primary + 1 background）× 7/14/28/56 天窗 × `pre/post`，字段含 `nC/nL`、有效情感数、加权数、`J_raw/J_equal`、熵、负面率及 `status`。
- `topic_changes`：182 行 = 同样 7 个事件 × 28 天 × 2 组 × 13 主题；含 `share_before/share_after`、`delta_pp`、`ci_low/ci_high`、`rel_pct*`、`rel_allowed`、`q_BH`、稳健性检查字段、`status` 和 `tier`。

使用约定：

1. **事件窗是 UTC 半开区间 `[window_start_utc, window_end_utc)`**。`pre` 在事件日结束、`post` 从事件日开始；没有单独的“事件当天”桶。
2. V1→V6 联动时，以事件窗开始/结束、`g` 和非 test 筛 A6 分享索引，`date_utc >= window_start_utc && date_utc < window_end_utc`。窗口计数 `nC/nL` 与该筛选对账。
3. `delta_pp` 的单位是百分点，是变化主指标。`rel_pct` 是百分比，仅在 `rel_allowed=true` 时显示；`tier` 是 A4 的证据稳健性分级，不是因果等级。`rel_allowed=false` 的 21 行，`rel_pct/rel_ci_low/rel_ci_high` 为 `null`，只能显示“不可计算”或“基期不足”。
4. `rel_pct_raw` 为源表诊断值，已保留；**`rel_allowed=false` 时不要把它当作可展示的相对变化**。
5. `J_equal_low/high` 是等量重抽的波动范围，不是外层抽样置信区间；详细指标解释在 `meta.metric_notes`，事件分级规则在 `meta.event_tier_rule`。
6. 页面需要主事件时可直接用 `meta.primary_events`（或 `events[].primary`）；背景事件由 `meta.background_events` / `background` 单独标识。alternate 事件在 `events` 清单中存在，但不在固定窗口和主题变化表中。

`meta.counts` 记录 13/56/182；`meta.aggregate_status_counts` 给出状态与 tier 汇总。事件窗和主题变化同样是描述性结果，且受 `content_time_valid=false` 限制。

## 5. V6：A6 代表性证据

来源：[A6_代表性文本.csv](../../reports/A6/E2_代表性文本/A6_代表性文本.csv)。`records` 共 1,222 条，全部是非 test，字段与 A6 源表 31 列一一对应，`meta.field_dictionary` 内嵌原字段字典。

| 证据类型 | 行数 | 主要视图 | 查询键 |
|---|---:|---|---|
| `topic_highweight_example` | 78 | V2 | `g`、`topic_id` |
| `term_occurrence_example` | 460 | V3 | `g`、`term`、`origin_rank` |
| `event_window_example` | 216 | V1/V2 | `event_id`、`phase`、`g`、`topic_id` |
| `topic_pair_highweight_example` | 468 | V2/V6 | `g`、`pair_a`、`pair_b` |

其他计数：C/L 各 611 条；`origin_module` 为 A1 546、A3 460、A4 216；不同 `share_id` 991 个、不同 `body_hash` 990 个。`evidence_id` 是唯一主键。

查询实现要点：

- 按主题查 V2 证据时，不要只查 `topic_id`：主题对证据的 `topic_id=null`，应同时检查 `pair_a === topic|| pair_b === topic`；`topics` 是空格分隔的 M6 标签，也可按 token 判断。
- `view_refs` 是空格分隔的原始字符串（如 `"V2 V6"`），先按空白 split 再做包含判断。
- `term` 只覆盖 A3 官方自然/R3 Top30 并集的 115 个词项，每词每组最多 2 条；**其他合格词在代表性表中没有，不等于词项无命中**，应按 A3 词项/`body_hash` 回查索引或运行 `lookup_evidence.py`。
- 证据行只用于回查原文语境，`meta.not_probability_sample=true`。不得用 1,222 条示例估计比例、效应或不确定性。`excerpt` 是短摘录，不是全文；`url` 可能失效；日期是分享日期。
- A5 补充消息不在本表，`meta.a5_layer.included_in_this_file=false`。V5 继续只走 A5 自己的契约和证据。

### 空结果、低支持与 test 隔离

`meta.empty_result_policy` 把三种语义写进文件：

1. **非 test 索引/证据确实无匹配**：显示“暂无匹配”；不要扩写成“整个语料库为 0”。
2. **筛选组合没有预计算或不在示例覆盖内**：显示“未预计算/暂无示例”，不要用模拟记录补齐，也不要沿用总体 CI。
3. **仅 test 命中**：按契约显示“测试集隔离未展示”，不是 0。测试集 670 条的缺失情感不得补中性，也不进入 A2 比例分母。

本证据文件与索引分片均**不包含任何 test 行**。因此需要精确识别“仅 test 命中”时，必须由持有完整索引的可信查询端（服务端，test 行不返给浏览器）返回该状态；静态分片本身只能证明“非 test 已发布范围内无匹配”。详见下一节。

## 6. 完整非 test 索引：获取方式与静态分片

### 6.1 权威完整索引在哪里

完整统一索引的本地权威文件是工作区的：

- `数据分析/证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.csv.gz`：220,832 行 × 49 列，42,270,983 字节，SHA-256 `40d991d3d3a4b695135b9711db384a1a5af29dd4ea52c1b33f9e396a68c8fbee`；
- 同内容的 `A6_分享实体索引.pkl`（更大，本地）。

这是**含 670 条 test 的全量索引**，没有进入 Git 常规文件，不能直接当前端静态 URL。它应按契约保留用于对账，不把 test 行发布到浏览器。常规前端取数以前端可访问的静态分片为准。

### 6.2 已提供的静态分片包

[分片清单](../../src/frontend/public/data/a6_share_index_manifest.json) 指向 [a6_index 目录](../../src/frontend/public/data/a6_index/) 下 104 个 `.json.gz`：

- 覆盖全部 **220,162 条非 test** 分享，49 列一列不少；C 198,690 条、L 21,472 条；
- 按 `quarter × g` 分片（54 个有数据的季度），文件名 `{quarter}_{g}.json.gz`，清单按季度升序、组 C/L 排序；
- 每个分片是 gzip 压缩的紧凑 UTF-8 JSON：`{meta, columns, records}`；`columns` 给出 49 列顺序，`records` 是对象数组，保留源字段和类型；
- 压缩合计约 46.4 MiB，未压缩约 264.6 MiB；单分片最大约 3.5 MiB（压缩）/ 19.8 MiB（未压缩）；
- 清单逐片给出 `row_count`、`date_min/date_max`、压缩后 `bytes`、`uncompressed_bytes`、`sha256`；`meta.row_count` 是完整非 test 总数；104 片没有重复或遗漏。

分片是**完整非 test 索引**，不是代表证据表：支持按 `g/date/topic/topics 多标签/sentiment/share_id/body_hash/body_id/来源` 等列过滤，也可按 `body_hash` 从 A3 词项回连。它不含新闻全文与 A5 消息。

> `source_metadata.share_count_body` 是源索引中同正文在全量（含 test）的分享次数，这是一个已冻结的源字段；保留它不会把 test 行变成可见记录。

### 6.3 清单路径与 gzip fetch 示例

清单的 `shard.path` **相对清单所在目录**（即 `data/`），不要把它当成站点根路径。浏览器可直接用 `new URL(shard.path, manifestUrl)` 解析；如果站点 `BASE_URL` 带子路径也能工作。

```ts
const baseUrl = new URL(import.meta.env.BASE_URL, document.baseURI);
const manifestUrl = new URL("data/a6_share_index_manifest.json", baseUrl);

async function fetchJson(url: URL) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`数据加载失败: ${response.status} ${url}`);
  return response.json();
}

// 宿主可能给 .json.gz 设置 Content-Encoding: gzip（此时 fetch 已解压），
// 也可能把它当普通文件原样返回（此时用 DecompressionStream 解压）。
async function fetchGzipJson(url: URL) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`分片加载失败: ${response.status} ${url}`);
  const encoding = (response.headers.get("content-encoding") ?? "").toLowerCase();
  if (encoding.includes("gzip")) return response.json();
  if (!response.body) throw new Error("当前浏览器不支持响应流或 DecompressionStream");
  const jsonStream = response.body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(jsonStream).json();
}

const manifest = await fetchJson(manifestUrl);

async function loadNontestIndex(opts: { from?: string; to?: string; groups?: string[] } = {}) {
  const wantedGroups = new Set(opts.groups ?? ["C", "L"]);
  const selected = manifest.shards.filter((shard: any) =>
    wantedGroups.has(shard.g) &&
    (!opts.from || shard.date_max >= opts.from) &&
    (!opts.to || shard.date_min <= opts.to)
  );
  const payloads = await Promise.all(
    selected.map((shard: any) => fetchGzipJson(new URL(shard.path, manifestUrl)))
  );
  return payloads.flatMap((payload: any) => payload.records);
}
```

`DecompressionStream("gzip")` 需要较新的浏览器（Chrome/Edge 80+、Firefox 113+、Safari 16.4+）；不支持时请提示浏览器过旧，不能静默显示 0 条。若静态宿主只能原样返回 `.gz` 且目标浏览器较老，可在构建时把所需季度分片解压为普通 JSON 后再发布，`bytes/sha256` 则以未压缩文件另算。

### 6.4 查询建议与 test 的静态边界

- **按时间/组取数**：只选与目标时间范围相交、目标组的季度分片并并行 fetch；拿到后在浏览器按 `date_utc`、`g` 过滤。日期是字符串 `YYYY-MM-DD`。事件窗回查用 `date_utc >= window_start_utc && date_utc < window_end_utc`。
- **按主题取数**：`topics` 是空格分隔的多标签字符串。用 token 包含判断，例如 `row.topics?.split(/\s+/).includes("T07")`；不要用字符串子串或只查 `primary_topic`。`T01..T13` 是 13 个连续权重列，不是二值命中。
- **按情感取数**：用 `sentiment === "negative|neutral|positive"`。所有已发布的非 test 行都有非空标签。
- **按词项取数**：索引没有词项计数矩阵。用 A3 的词项命中 `body_hash` 去重后连接索引，再按当前 `g/date` 过滤；A3 的 `n_C/n_L` 是正文数，V6 的分享数可因重复分享更大，不能混为同一计数。
- **空结果**：只说“当前非 test 索引无匹配；测试集已隔离、未参与检索”。静态分片不含 test，无法区分“全量也确实为 0”和“仅 test 命中”；要准确显示后者，需要一个能查询完整索引但只返回状态/计数的可信服务端，**不能把 test 行打包给前端**。
- **A5**：不在此索引，不参与课程新闻的计数与 query；V5 继续独立。

## 7. 联调时可直接使用的状态速查

| 字段/情形 | 前端行为 |
|---|---|
| A4 `status=insufficient` | 显示“样本不足”；可展示计数，不解释份额/变化 |
| A4 `status=exploratory` | 显示“探索性”；不作主要结论 |
| A4 `status=event_ok` | 显示“事件窗口可用”；仅作描述性比较 |
| A4 `status=primary` | 显示“主口径样本量”；仍非因果 |
| A4 `rel_change_allowed=false` / `rel_allowed=false` | 显示“相对变化不可计算”；对应数值为 `null`，不写 0% |
| A4 主题 `share=null` | 零分母“暂无数据”，不补 0 |
| A4 主题 `topic_support=low_topic_hits` | 显示低主题命中/低支持；不能把原始 0 画成有效 0% 份额 |
| A6 代表证据无匹配 | 可能是零匹配，也可能是未预计算/非示例；不能据此估计总体 |
| A6 仅 test 命中（需完整索引查询） | 显示“测试集隔离未展示”，不是 0；静态非 test 分片不提供该判定 |
| A5 | 独立补充层，只使用 A5 契约/证据，不并入 V1/V2/V6 的课程新闻结果 |

## 8. 复现与校验

在仓库根目录生成：

```powershell
python -X utf8 scripts/export_a4_a6_frontend_data.py
```

- A4 与 A6 代表证据的源表使用仓库内冻结报告副本，可离线重建；
- 生成索引分片还需要完整本地 `A6_分享实体索引.csv.gz`。默认路径是工作区的 `数据分析/证据提取与数据导出/E1_统一实体索引/A6_分享实体索引.csv.gz`；也可用环境变量 `A6_INDEX_CSV_GZ` 指向它；
- 脚本会校验索引的 SHA-256/字节数与 A6 E1 说明、检查 220,832/220,162/670 行、确认非 test 且 `default_visible=true`，并拒绝覆盖成含 test 的分片。

对应测试：

```powershell
python -X utf8 -m unittest tests.test_a4_a6_frontend_export -v
```

本次 **14/14 通过**。检查内容包括：四张 A4 主表逐字段、逐行对回源 CSV；低支持/零分母/相对变化守卫；事件窗半开语义与事件键；A6 1,222 条证据逐行、类型/组计数与 A5 隔离；104 个分片的 gzip 字节数/SHA-256/行数/列数、全量非 test 唯一键、代表证据的 `share_id/body_hash/date/sentiment` 对回索引；以及重新生成结果与落盘 JSON 完全一致。若克隆中缺少完整本地索引，只有“分片确定性重建”这一项会跳过，其余对已提交分片的校验照常运行。

生成脚本：[export_a4_a6_frontend_data.py](../../scripts/export_a4_a6_frontend_data.py)；测试：[test_a4_a6_frontend_export.py](../../tests/test_a4_a6_frontend_export.py)。
