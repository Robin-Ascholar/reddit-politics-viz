# 综合项目题库与评分标准

整理自[课程主页](https://zniu.notion.site/26271-41f26a26dc4280cda63cec57033c3429)和[题库原文](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)，核对日期：2026-12-13。本文件为要求摘要，选题时应同时核对原文。

## 所有题目的共同要求

1. 至少一步实质性数据处理，例如清洗、实体匹配、文本抽取、多源整合或特征计算，并说明处理流程。自行整理的数据逐条注明出处。
2. 至少覆盖四类内容中的两类：树与网络、文本、地理时空、多维与时序。
3. 回答题目给出的 3 个必答问题，并自提至少 1 个问题。
4. 至少 3 个联动视图，并至少使用 1 项题目列出的必选技术；具体技术项见各题要求。
5. 至少 3 条通过系统交互得到的非显而易见发现，每条附交互路径和证据截图。
6. 使用[综合项目报告模板](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)。允许使用 AI 编程助手，但须说明使用环节以及组员自己的设计与分析判断。
7. 同题小组独立完成，不共享代码和报告。

可自选题目：按“数据、课程内容、必答问题、必选技术”写出提纲，先发至 `zniu@tju.edu.cn` 评估工作量，获得同意后再登记。

## 1. 天津大学（北洋大学）学科与人物演变的可视分析

**数据与内容：** 从校史、维基百科、院系沿革等资料自行整理不少于 100 条事件，涵盖学科设立、合并、拆分、迁出及人物流动，每条注明出处。1952 年院系调整可交叉参考天大、南开、北大等校史。覆盖树与网络、地理时空、时序。

**三个必答问题：**

1. 1952 年哪些学科从天大流出、流向哪些院校？哪些学科流入？
2. 北洋大学至今经历几次大的学科重组？重组前后层次结构怎样变化？
3. 代表人物在哪些城市和机构之间流动？模式怎样随年代变化？

**必选技术（任选其一）：** 随时间演变的层次结构（如 icicle、sunburst、Sankey）；地理流向图。系统需要支持分析，可另加叙事模式作为加分项。

**参考：** [Mapping Historical New York](https://mappinghny.com/case-studies?caseStudyId=farm-to-city-bk&caseStudyStep=0)、[150 years of Nature](https://www.nature.com/immersive/d42859-019-00121-0/index.html)、[Visual Data Storytelling Contest](https://visstory.github.io/)、[Bullies and Victims](https://kwon.io/bullying/#)、[PacificVis contest](http://pacificvis.snu.ac.kr/programs#contest)、[天津大学维基百科](https://zh.wikipedia.org/wiki/天津大学)。其余参考见题库原文。

## 2. 降维投影质量的可视分析（HUMAP 重现与对比）

**数据与内容：** MNIST、Fashion-MNIST，以及一个公开单细胞数据集（如 PBMC 3k）。覆盖多维与层次结构。

**三个必答问题：**

1. HUMAP 各层投影中，哪些类别上层合并、下层分开？与原标签层次是否一致？
2. 相比 UMAP、t-SNE，HUMAP 的邻域保持（如 trustworthiness、continuity）哪里好、哪里差？差异集中在哪些点或类别？
3. 投影中看似混在一起的点，在原始高维空间是否真的相近？

**必选技术：** 逐点投影误差编码（按邻域保持度着色或连线）；不同层次投影的下钻联动。只调用 humap 画散点图不算完成，需要邻域、降维等机器学习基础。

**参考：** [HUMAP 论文](https://arxiv.org/abs/2106.07718)。

## 3. 社交网络中自我感知中心性的可视分析

**数据与内容：** [Perception of own centrality in social networks（PNAS）](https://www.pnas.org/doi/abs/10.1073/pnas.2420334122?af=R)文末公开数据。覆盖网络、多维。

**三个必答问题（按实际字段可适当调整）：**

1. 谁高估或低估了自己的中心性？偏差与实际网络位置（度、介数、社区）有什么关系？
2. 不同社区或群体间偏差是否不同？
3. 改用度、介数、特征向量等中心性后，结论是否稳定？

**必选技术：** 节点链接图与矩阵或属性视图联动；对感知值与实际值的偏差作专门编码。数据较小，需要通过多种中心性、社区检测、稳健性检查等补足分析深度。

## 4. 经典可视化论文重现与 AI 对照

**限选以下三篇之一：**

- [Document Cards: A Top Trumps Visualization for Documents](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)，附[演示视频](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)。
- [Literature Fingerprinting: A New Method for Visual Literary Analysis](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)。
- Parallel Tag Clouds to Explore and Analyze Faceted Text Corpora（Collins、Viégas、Wattenberg，IEEE VAST 2009）。

**数据与内容：** 用新语料重现，如从[vispubs.xlsx](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)选不少于 100 篇 IEEE VIS 论文并获取全文，或中文语料。覆盖文本及至少另一类内容。

**三个必答问题：**

1. 重现图示与原论文有哪些一致与不一致？原因是什么？
2. 在新语料上揭示了哪些文档或作者之间的差异？
3. 相比大模型直接生成摘要或特征，哪些任务更好或更差？设计小实验回答，例如请同学完成检索或比较任务。

**必选技术：** 自己实现原论文核心算法，如关键词提取、文本分块特征计算，不能只调用现成可视化库。

## 5. Reddit 政治倾向的大规模文本可视分析

**数据与内容：** [Reddit Ideology Database](https://data.mendeley.com/datasets/2tdr9sjd83/1)，报告说明数据规模和抽样方法。覆盖文本、时序，可选网络。

**三个必答问题：**

1. 不同政治倾向群体讨论同一话题时，用词和情感有什么差异？
2. 自选 2–3 个重大事件，比较事件前后群体话题与活跃度变化。
3. 哪些用户或社区跨倾向互动最多？互动讨论什么话题？

**必选技术：** 主题模型或词嵌入，加对比型文本可视化（如 Parallel Tag Clouds 风格或差异词云）；时间线与文本视图联动。

## 6. 城市移动轨迹的时空可视分析（含 Minard 设计对比）

**数据与内容：** 至少一个月的 [NYC TLC 出租车数据](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)，或 [OpenSky 航班数据](https://opensky-network.org/)。Minard 对照数据来自 R 包 HistData 的 `Minard.troops`、`Minard.cities`、`Minard.temp`。覆盖地理时空、时序，可选 OD 网络。

**三个必答问题：**

1. 工作日/周末、白天/夜间的 OD 流量空间结构有什么不同？
2. 哪些区域或时段异常？怎样通过系统发现并确认？
3. Minard 式流量带、OD 矩阵、边捆绑中，哪种最适合回答问题 1？用 Minard 行军图作对照，说明设计取舍。

**必选技术：** OD 流向图或边捆绑；时间刷选与地图联动；百万级数据的聚合或分层渲染。

## 7. IEEE VIS 文献数据集的可视分析

**数据与内容：** 课程附件 [vispubs.xlsx](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)，缺少引用或作者机构等字段时可从 OpenAlex 或 Semantic Scholar 补充。覆盖文本、网络、时序。

**三个必答问题：**

1. 研究主题怎样随年份兴起、合并和衰落？
2. 合作网络有哪些核心团队？团队研究主题是否分化？
3. 哪些引用关系中的论文连接了不同主题，起到桥梁作用？

**必选技术：** 主题演化视图（如 ThemeRiver、主题流）与合作网络或引用网络联动。与 VitaLITy、[vispubs.com](https://vispubs.com/)等已有系统比较，说明新增的分析支持。

## 8. VAST Challenge 可视分析

**数据与内容：** 从 2019 年及以后的 VAST Challenge Mini-Challenge 任选一题，见[VAST Challenge 赛题汇总](https://zniu.notion.site/42e26a26dc4280e5b070d6991c300a00)。课程内容至少覆盖两类，具体随题目确定。

**必答问题：** 完成所选 Mini-Challenge 至少 3 个官方问题，逐条回答；同时满足共同要求中的至少 1 个自提问题。

如果有官方答案或获奖作品，应说明自己发现与其异同。原题未单列必选技术，具体方案需围绕所选赛题及共同要求设计。

## 评分标准

**门槛：** 至少两个视图通过共享数据状态发生实际联动，例如刷选、高亮、同步缩放或参数联动；独立页面展示且没有联动机制，综合项目直接不及格。

通用要求写的是至少 **3 个联动视图**，评分门槛写的是至少两个；实现时按三个及以上规划，同时满足两处要求。

| 评分项 | 分值 | 需要提供的依据 |
| --- | --- | --- |
| 明确的分析目标与任务 | 20 | 系统回答哪些具体问题，如比较、趋势、异常或结构探索 |
| 可视化设计依据 | 20 | 关键图形、位置/颜色/大小等编码怎样服务分析任务 |
| 可辨识的分析过程 | 25 | 概览到细节、选择到比较再到结论的交互流程 |
| 非显而易见的分析发现 | 30 | 至少 3 条，逐条提供交互路径、推理和证据；仅截图不计 |
| AI 使用说明 | 5 | AI 参与的环节，以及组员自己作出的设计和分析判断 |
| 合计 | 100 | 以上五项在满足联动门槛后评分 |

提交格式、文件大小和答辩安排见[项目说明](README.md#评分与交付)。
