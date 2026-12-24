# 预处理与前期分析交接

## 先读什么

基础包保留全量观察与原文；新增的 analysis_ready 包提供供模型选择的正文和完整分块。两层通过 document_id 关联，模型层另有 model_document_id，用于标识编码/HTML/页尾处理后的正文。同一正文在不同社区、日期的观察仍保留，不将分块当成新增文章。

- [基础预处理状态](../reports/预处理交付说明.md)：原始快照、全量记录和基础清洗。
- [质量与前期分析](../reports/预处理质量与探索性分析.md)：实际保留率、时间/来源对照、事件候选和用词基线。
- [个人模块交付与 AI 使用](个人模块交付与AI使用说明.md)：本分支的可复现工作证据及需要本人确认的决策。
- [数据接口](data-contract.md)：来源、记录类型、时间和身份定义。
- [V3 词汇统计交接](v3-lexical-handoff.md)：真实词频、文档出现率、可配置评分试算及前端聚合文件；参数尚待分析负责人确认。
- [V3 完整文件下载](../data/releases/v3-lexical-2026-12-21/README.md)：完整计数缓存、全部评分、诊断上下文和标注备份，均已通过同仓库 Release 提供。

## 数据包和关联键

| 文件 | 单位 | 用法 |
| --- | --- | --- |
| `data/processed/analysis_ready/<source>/record_index.parquet` | 每条基础来源记录 | 全量分母、社区/时间、文本规则、模型正文和分组关联 |
| `document_index.parquet` | 每个基础正文指纹 | 原始/模型词数、清洗变更、质量问题、三档资格和 split |
| `model_chunks.parquet` | 每个推荐模型正文的片段 | 模型输入，含词位置、重叠、新增词数和稳定 chunk_id |
| `review_sample.csv` | 分层选择的来源记录 | 正常/异常及各社区的首中尾片段，默认 pending_human_review |
| `summary.json`、`manifest.json` | 每个来源一个包 | 规则、来源、计数、文件校验值与限制 |

`<source>` 分别是 course、binghamton、arctic。处理前后均按来源分开；2024 合格子集与原始文件不能相加。`message` 仍表示类型未知的序列化消息，不能直接改成 comment。

推荐关系为：`record_id → document_id → model_document_id → chunk_id`。已有基础包中的 num_upvotes/num_comments/score、author/native_id、原始文件和源行信息，以 record_id 和 record_index 做一对一关联。压缩交接包另带轻量 observation_attributes.parquet，方便读取这些字段，不必加载全量原文。

## 文本规则及选择依据

1. 原始记录不删除。模型层修复明确残留的 HTML，使用 ftfy.fix_encoding 做保守编码修复；关闭空格字节猜测、丢失字节替换和不一致 UTF-8 片段修复。原文与基础清洗文本仍可追溯。[配置依据](https://ftfy.readthedocs.io/en/latest/config.html)。
2. 移除两类完整匹配、位于文章末尾的已知网站声明，并要求前面仍有至少 50 词；另用多个固定提示共同确认 WordPress 登录/通知和 Insticator 评论界面，从界面起点移除后续内容。这些规则只处理文章，不按泛化的政治词、人名、“订阅”或 commenting 等词截断正文。缺少可靠边界的正文/评论混合页面仍待人工裁定。
3. 未展开的搜索模板、纯错误页、纯 URL、严重编码损坏进入排除队列。严重编码损坏采用有界片段中替换字符比例 ≥2% 且字母占比 <60% 的规则，不能将其解释为语言识别。
4. 长度单位为**空白分词数，不是模型 token 数**。课程文章的 lenient/recommended/strict 最低词数为 20/50/100，上限为 100000/100000/10000；其他文本最低为 1/1/3 词，保留 “No!” 等短评论的默认资格。
5. 对 ≥2000 词正文，检查首尾最多合计约 64000 字符的五词片段重复率。≥85% 时，推荐/严格档隔离；宽松档保留用于敏感性对照。它是重复警报，不是人工认定垃圾的金标准。
6. 对推荐正文完整分块，默认每块 384 词、重叠 48 词。new_words 在全篇求和等于正文词数。分块重构必须恢复 model_document_id 对应的完整文本，不静默截断。

三档阈值是可复现的分析输入策略，不代表普适最优阈值或经人工验证的准确率。推荐档是在保留内容与隔离明显抓取问题间的工作选择；分析同学可以结合规则敏感性、人工样本和所选模型复核。采用严格档时按 is_strict 过滤；宽松档中额外记录尚未生成模型分块，应从基础正文按同一清洗流程重建，不能误以为它们已有推荐分块。

## 防止重复内容泄漏

相同模型正文分为同一组；课程文章中规范化后相同 URL 的不同正文也归为同一组。URL 规则仅处理 HTTP(S) 主机、常见跟踪参数和片段，不合并所有同域名文章，也不猜测媒体公司归属。

训练/验证/测试按组的固定种子哈希分为约 80%/10%/10%。这是组级近似比例，不强制每类每月正好相同比例。可以用于后续模型开发的固定分组，不能保证所有语义近重复都被识别，也不能用于宣称模型具有未来预测能力；时间预测需另行使用时间留出设计。

## 分析同学怎样读取

在仓库根目录使用 Python 3.12，安装 requirements-analysis.txt。

```python
from pathlib import Path
from src.analysis.handoff import iter_model_chunks, iter_records_with_predictions

folder = Path("data/processed/analysis_ready/course")
for chunk in iter_model_chunks(folder, split="train"):
    text = chunk["text"]
    # 用所选模型的 tokenizer 再按 token 上限分批；词块不等于 token 块。
    # 保存 chunk_id、model_document_id、位置和模型版本。
    break

# 真实模型结果应先按模型设计聚合到每个 model_document_id 一条。
# 未提供预测时不会补造主题或情感。
for row in iter_records_with_predictions(folder, predictions=[]):
    assert row["prediction"] is None
    break
```

topic_id、sentiment_label、sentiment_score 的定义、模型和验证由负责结果分析的同学确定。接口拒绝重复正文预测、未知模型正文 ID，以及尚未聚合的 chunk_id 级结果。预测回连保留所有社区观察，缺失预测明确标记 not_available，被排除记录标记 excluded。

词块有重叠，不能将每个词块计为独立文章，也不能重复累加重叠词数。是否对各块模型输出求均值、加权、截断或重新汇总，应按所用模型定义；本接口没有替分析同学做这一决定。

## 已完成的前期实验

- 覆盖和规模：比较两社区逐月观察数、各自语料内占比、长度分布和筛选保留率。
- 来源混杂：按 URL 主机统计占比、HHI 和有效主机数；“主机”不等于媒体机构，更不是政治倾向标注。
- 时间配平：在共同月份，每个社区每月至多 20 个不同正文，两组配对等量；同一月同一社区的重复正文不重复抽取。
- 时间×来源配平：只在双方共同月份与共同主机的单元中抽取等量正文，每个单元每组至多 5 个，每月每组至多 20 个。另设 source_control_reference，使基准与来源控制组具有完全相同的每月、每社区样本量，再比较 Top 词稳定性，减少样本规模和时间权重差异。
- 用词基线：比较每千社区—月份—正文样本单位的词出现率；换种子、控制来源和采用严格质量档后比较 Top 词集合变化。一个词在一篇正文中重复出现仍只计一次，不将其当作用户说话频次或显著性检验。
- 事件筛选：2016/2020 美国选举、2021 国会山事件，分别提供前后 7/14/30 天记录数、文本合格数和关键词候选数，事件当天单列。关键词是候选检索，不是真实主题标签，不是因果结论。
- 互动可用性：保留存档样本父节点和作者缺口，不计算缺乏覆盖支持的完整跨政治倾向用户排名。

这些静态探索是后续交互分析的输入，不替代课程要求的主题模型/词嵌入、至少三个联动视图和三条附交互证据的最终发现。分析同学需要继续做同话题筛选、情感有效性检查、事件解释和交互证据收集。

## 复现与本地交付

已有三个基础处理包时：

```bash
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt
python -m src.preprocessing.prepare_analysis --source all
python -m src.analysis.exploratory
python -m src.analysis.verify_handoff
python -m src.preprocessing.package_handoff --source all
```

新克隆工作区先运行 Release 恢复和基础预处理，见[基础运行说明](../src/preprocessing/README.md)。已有相应输出时，重建命令必须显式加 --overwrite；验证命令不覆盖输出。

交接 ZIP 在本地位于 `.data-release/handoff/`，并通过同仓库的 [preprocess-2026-12-20-v1.2 Release](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/preprocess-2026-12-20-v1.2) 提供下载；每个来源单独一个包，附 SHA256SUMS；ZIP 内另有逐文件大小和 SHA-256。它包含模型输入、完整来源记录属性以及可用的路径/父节点结构。**普通 Git 推送和 clone 不包含这些 ZIP 和 Parquet**；从 Release 下载，或由接收方自行复现。包大小和下载 URL 也记录在[版本清单](../data/releases/preprocess-2026-12-20-v1.2/manifest.json)。拿到 ZIP 后在同版本仓库根目录解压；代码和汇总报告通过 Git 同步。

接收三个 ZIP 和 SHA256SUMS 到同一目录，先在该目录运行 `sha256sum -c SHA256SUMS`。然后在仓库根目录用下面的 Python 检查包内文件并解压（修改 received 指向接收目录）：

```python
from pathlib import Path
from zipfile import ZipFile
from src.preprocessing.package_handoff import verify_archive

received = Path("/path/to/received")
for source in ["course", "binghamton", "arctic"]:
    archive = received / f"{source}-analysis-handoff-v1.2.zip"
    verify_archive(archive, f"data/processed/analysis_handoff/{source}/bundle_manifest.json")
    with ZipFile(archive) as bundle:
        bundle.extractall(".")
```

模型输入解压到 `data/processed/analysis_ready/<source>/`；来源属性、canonical_manifest 和关系表位于 `data/processed/analysis_handoff/<source>/`。observation_attributes.parquet 与 record_index.parquet 按 record_id 一对一关联；基础作者/互动数不在 model_chunks 中，也不能从词块反推。

## 接收方验收

接收方至少确认：来源身份与版本正确；基础和推荐分母不同；模型块能读取且词数完整；同一文章不会跨 split；模型分词器满足 token 限制；预测回连没有重复或丢行；图表使用一致分母；缺失用户/父节点不被补造。可执行 verify_handoff 验证已有完整工作区；单独接收的轻量 ZIP 使用包内清单校验和 iter_model_chunks 读取，不声称本机拥有原始基础包。

review_sample.csv 是只读生成物。复制到包外再填 reviewer、decision、notes；未经学生本人查看的样本，不能填“学生人工已通过”。当前片段复核记录见[AI 辅助抽查记录](../reports/预处理样本复核说明.md)。
