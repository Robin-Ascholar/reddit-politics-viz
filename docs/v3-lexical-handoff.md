# V3 差异词：统计、文件与验收

本模块负责文本计数、试算、质量核验和前端数据交付。当前状态为 `exploratory_pending_analysis_confirmation`；分析负责人尚未确认先验强度、停用词方案及最终比较范围。现有结果可以用于联调和讨论，页面应注明“试算”及其样本范围。

## 文件在哪里

| 文件 | 用途 |
| --- | --- |
| [term_comparison.json](../data/exports/v3/term_comparison.json) | 时间配平主结果，结构与新版 V3 类型一致 |
| [term_comparison.csv](../data/exports/v3/term_comparison.csv) | 同一批展示候选的扁平表，便于核查 |
| [metadata.json](../data/exports/v3/metadata.json) | 参数、来源、输入哈希、各队列分母和待确认项 |
| [sensitivity.csv](../data/exports/v3/sensitivity.csv) | 停用词、先验强度、来源/时间配平和质量档对照 |
| [monthly_denominators.csv](../data/exports/v3/monthly_denominators.csv) | 各队列逐月、逐社区样本数 |
| [quality_checks.json](../data/exports/v3/quality_checks.json) | 程序检查状态；人工复核仍为 pending |
| [manifest.json](../data/exports/v3/manifest.json) | 小型交付文件的大小及 SHA-256 |
| [term_diagnostics.csv](../data/exports/v3/term_diagnostics.csv) | 每个交付词的单篇贡献占比及词频/覆盖率方向冲突 |
| [stress_sensitivity.csv](../data/exports/v3/stress_sensitivity.csv) | 每篇每词封顶 1 次/5 次的压力对照 |
| [diagnostics.json](../data/exports/v3/diagnostics.json) | 贡献度诊断范围、参数与待人工核验状态 |

另有六份以队列名命名的 JSON，便于比较。原始计数 Parquet、全部评分 CSV、样本成员和上下文警报保存在本地 `data/processed/lexical/course/`，受 `.gitignore` 排除；它们包含可追溯标识或较大表格，不随普通 Git 提交。公开交付目录只含聚合结果，不含文章正文、用户信息或逐篇标识。

完整文件现已通过同仓库 [V3 Release](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/v3-lexical-2026-12-21) 提供，包括完整计数与诊断、源码聚合包、标注及原始空白 B 备份。下载入口、大小和校验方法见 [完整交付下载](../data/releases/v3-lexical-2026-12-21/README.md)。`git clone/pull` 只同步代码和小型文件；需要计数缓存时另下载 full-counts ZIP。

## 对图片五个问题的回复

1. **算法。** 已实现 Monroe 等（2008）的两组加权 Log-Odds，使用共享的合并词频经验先验，并输出未标准化平滑差值 `logOdds` 与标准化 `zScore`。原文对应公式 16、20、22、23。先验总强度暂设 1000，并给出 100、10000 的敏感性结果；它是本次试算参数，不能宣称已经由小组确认，也不是论文规定的通用最优值。[论文原文](https://languagelog.ldc.upenn.edu/myl/Monroe.pdf)。
2. **方向和阈值。** 与新版前端对齐：正分数为自由派方向，负分数为保守派方向；`|z|<2` 为 neutral，`|z|≥2` 为明显偏好候选，`|z|≥3` 为强偏好候选。这些是探索性筛选档位，不提供经过多重比较校正的显著性判断，也不推断作者个人政治立场。
3. **文档出现率。** `docRate = docFreq / docTotal`，取值 0–1。一篇样本内出现多次，docFreq 仍只加一。默认不按出现率过滤，先要求两组累计 docFreq≥5；可配置 `minimum_document_rate`，若非零则要求至少一组达到该比率。两项门槛都在完整计数之后执行，不改变词数分母或背景先验。
4. **停用词。** 试算对齐冻结 E3 的 S3：通用词、新闻模板词、媒体来源词，保留政治人物。S1/S2/S4 也提供对照。词表在分析端统一应用，前端不再加另一套约 40 词过滤，以免图表与统计分母不一致；是否提供切换按钮由前端组决定，切换时必须读取对应配置的结果或重新计算。
5. **交付。** 当前真实聚合文件已经生成，可供前端联调；正式采用前还需确认上述口径。统计离线计算，前端负责读取、显示和两档分数筛选。无需在浏览器重新实现评分算法。

## 计数与样本单位

- 仅用课程 `analysis_ready/course` 的推荐资格文章，排除无日期或非目标社区的记录。不混入 2024 补充数据，不读取主题模型预测或人工标注表。
- 首先按 `start_word/end_word/new_words` 重构完整正文，校验重叠、顺序及正文指纹；之后才分词，避免重叠词被重复累计。
- 分词与冻结 E3 一致：转小写后使用 `(?u)\b[a-zA-Z]{3,}\b`，只取至少三个英文字母的单词；不做词干化，不使用 TF-IDF 权重作词频。
- 主结果 `time_matched` 按共同月份配对等量抽取，每社区每月至多 20 个不同正文，种子 42。单位是“社区—月份—正文”；跨月重复正文可以作为不同样本单位，因此 docTotal 应解释为**样本篇次**。同一正文多次转载并不保证统计独立。
- `full_unique_in_group` 按社区—正文全局去重，同一正文在两个社区出现时双方各记一次，不采用“先读哪个社区就归给哪个社区”的规则。
- `time_domain_matched` 进一步按月份与主机匹配，每单元每社区至多 5 篇、每月每社区至多 20 篇。应与 `source_control_reference` 比较，两者逐月、逐社区样本数完全相同；主机不等于媒体机构。
- `time_matched_seed2026`、`time_matched_strict` 分别用于换种子和严格质量档对照，不应只挑看起来符合预期的一版汇报。
- `tokenTotal` 是本队列按当前停用词方案保留下来的全部词次数，统计于最低 DF 和展示 Top 截取之前。它不是空白词数、原文词数或模型 tokenizer token 数。
- S3 来自固定版本 scikit-learn 通用词与分析组扩展词的并集，共 377 个；其中含否定词和部分具有语义的通用词，专用于该词汇比较方案，不应拿去删除情感模型正文中的否定表达。资源记录了版本、来源和许可。

## 字段

JSON 是记录数组，与新版 `TermComparisonRecord` 对应：

```text
term: string
zScore: number                 # 正=liberal，负=conservative
logOdds: number                # 平滑后的未标准化差值，不是 zScore
preferredGroup: liberal | conservative | neutral
liberal / conservative:
  rawCount: integer            # 目标词出现次数
  tokenTotal: integer          # 本组完整保留词表的全部词次数
  per10k: number               # rawCount / tokenTotal * 10000
  docFreq: integer             # 含目标词的样本单位数
  docTotal: integer            # 本组全部样本单位数，包含未出现该词的样本
  docRate: number              # docFreq / docTotal
```

展示文件每方向最多 50 个偏好词，另含最多 10 个中性候选，按绝对 zScore 降序排列。前端“全部”表示全部交付候选，不代表完整词表。主文件有 110 行时，也不意味着仅计算了 110 个词。完整结果在本地 `*-scores.csv`。

前端接入时替换模拟 JSON，并同时展示试算状态和统计范围。当前代码读取固定 JSON；单凭替换文件，不能让其自动随全局日期、主题筛选改变统计。若要支持任意日期或主题组合，需要分析端按该范围重新聚合，或提供可查询的统计服务。**不能把全局分数贴到某个筛选后的话题上。**

## 运行与验收

在本分支仓库根目录，使用已配置的 Python 3.12 环境：

```bash
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt
python -m src.analysis.lexical
python -m src.analysis.lexical_diagnostics
python -m src.analysis.verify_lexical
python -m src.analysis.lexical_report
python -m unittest discover -s tests -v
python scripts/check_repository.py
```

已有输出时，生成命令会拒绝覆盖；检查后重建加 `--overwrite`。可用 `--start 2016-01-01 --end 2016-12-31` 指定包含边界的 UTC 日期，或复制配置后通过 `--config /path/to/trial.json` 改试算参数。每次重建替换的是本地这一版聚合交付，请在比较不同配置前保留输出副本。

`verify_lexical` 验证两份清单、样本成员单位、计数边界、分母、全部队列展示分数及主 JSON/CSV 一致性。验收不需要重新读取文章正文，但需要本地计数缓存；仅接收小型交付包时，可以校验包内 manifest 的大小/哈希，无法据此声称重跑过完整语料。

程序检查通过不等于人工验证通过。词汇差异还可能来自新闻来源、抓取模板、年代或事件分布。`quality_signal_examples.csv` 给出少量疑似网页词上下文；这些词也可能出现在正常报道中，故只进入核验队列，不自动删文，不写“人工已通过”。

`lexical_diagnostics` 另行重构主样本，先确认未经封顶的完整词频、文档频次与计数缓存一致，再计算单一正文贡献占比和每篇每词封顶 1/5 次的压力对照。单篇贡献≥20%仅触发上下文核验，不自动剔除；封顶改变了词数定义及其分母，因此作为敏感性对照，不能悄悄替代主方法。最高贡献正文的标识和片段保存在本地 `data/processed/lexical/diagnostics/highest_contribution_contexts.csv`，不加入公开聚合包。诊断命令可重复运行；重新执行主统计会移除旧诊断文件，需要再次运行诊断。

## 尚需队友提供或确认

- 分析负责人确认先验方案和强度、V3 停用词、统计单位与时间范围，以及是否需要出现率门槛。
- 如需按主题比较，提供可与本包 `model_document_id` 关联的最终文章级多标签结果和主题表；若使用另一套文章标识，需要提供映射，不能按行序猜测。
- 前端确认展示候选数量、按时间/主题联动方式，并展示样本单位和试算状态。
- 学生本人独立阅读高分词上下文及质量警报；AI 辅助抽查不能充当独立人工一致性验证。

本次工作对应的个人贡献是可复现的文本计数、配置整理、统计试算、敏感性对照、文件接口和验收工具；不把参数待确认、人工待复核或尚未完成的前端联动算作已完成成果。
