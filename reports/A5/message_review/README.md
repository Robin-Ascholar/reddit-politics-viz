# 2024 年跨社区参与消息复核

本次复核使用 2024 年 Binghamton 补充参考语料，时间范围为 2024-07-01 至 2024-12-01（UTC，右端不含）。分析单位是去重消息，关系是同一账号在两个社区都出现。账号的个人政治倾向未知，直接回复关系为 `null`。

## 样本与结果

从 [A5 账号社区参与表](../E6_正式分析与交付/A5_账号社区_参与长表.csv) 选择总去重消息不少于 5 条、在两端各至少出现一次的账号，取这些账号在相应两个社区的全部消息。用社区、原始作者、时间戳、原文按 A5 的 JSON 序列化计算 SHA-256。逐账号逐社区与 `w_uv` 对账。

| 社区对 | 共同账号 | 两端消息数 | 合计 | 多标签 | 与标题同文 |
|---|---:|---:|---:|---:|---:|
| Conservative–Democrats | 17 | 43 + 97 | 140 | 54 | 8 |
| Republican–Democrats | 4 | 11 + 22 | 33 | 13 | 7 |
| 共计 | 21 | | 173 | 67 | 15 |

两组的账号和消息指纹均无交集。这个口径复现了给出的 140 和 173 两个总数。未取得原始关键词规则、逐条命中记录或原始 173 条 ID 清单，所以不能核实原版的 57 个未命中项，也不能确认两份样本完全一致。A5 E4 的 110 条桥梁账号样本另有抽样规则。

[逐条标注](annotations.csv) 用完整消息指纹关联，[汇总](summary.csv) 按社区对及发言社区分组。每条消息可以贡献多个主题。173 条中 99 条涉及选举与竞选，47 条涉及意识形态与身份，39 条涉及媒体与社区，23 条涉及政策与治理。另有 7 条其他和 5 条语境不足。15 条与标题相同的消息保留在分母中，按可见标题编码。该样本仅描述这 21 个账号在指定社区的消息。

## 编码手册

这轮由 AI 逐条阅读正文、帖子标题及同一序列的前文，给出初标和中文判断依据。独立复核待完成。只编码消息本身表达的议题，前文用于解释代词、讽刺和省略。否定或引用观点也可涉及该议题。单纯提及姓名、地名、政党或链接时，不额外增加标签。多个代码直接连写，顺序不代表权重。

| 代码 | 适用范围 |
|---|---|
| E | 选举、竞选、民调、投票、候选人形象、提名、竞选资金 |
| P | 经济与民生、税收、住房、教育贷款、移民政策、公共治理 |
| I | 意识形态、党派认同、民主制度、性别、族群及身份争议 |
| M | 媒体报道、消息可信度、平台审核、传播与社区规则 |
| S | 社会文化、生活方式、群体行为和社会规范 |
| F | 外交、国际冲突、外国干预 |
| J | 法律责任、司法程序、判例与执法合法性 |
| V | 政治暴力、枪击、威胁、安保与应对 |
| O | 明确的闲聊、致谢或其他非主题内容，单独使用 |
| U | 指代或含义无法确定，单独使用 |

例如，讨论候选人能否在辩论中胜过对手，即使只用了代词也可标 E。评价学贷减免是否兑现并讨论其对投票的影响标 PE。双关指向不清的短句保留 U，不依据标题猜测立场。

## 社区证据

[社区表](communities.csv) 记录全部 23 个社区的候选方向、依据和待复核状态。以 2024 年美国选举为背景，优先使用当年社区自述或版务说明。明确党派定位可提出两党方向候选，社会主义单列，进步派候选仅有议题线索。其余 18 个保留未分类。置信度描述证据强度，所有候选均待第二人复核。此表为本轮整理，原版五个标签未提供。

标题统计按社区内不同原始标题字符串计数，另列包含 Trump 和 Harris 的标题数，忽略大小写。两列可以重叠，仅用于定位材料，不能据此判断立场。Conservative 可在本地 2024 年 9 月 11 日的 AutoModerator 消息中检索 Conservative-Only。Progressive 仅在本地找到 6 个不同标题，9 月 24 日森林法案帖不足以确定整体政治方向。其他三项引用当年公开版务记录。复核者应独立记录社区自述、日期、证据和判断，有分歧时保留待定。

## 复现与复核

在仓库根目录使用已安装 PyArrow 的 Python 环境。先按 [数据恢复说明](../../../data/releases/README.md) 恢复 2024 合格子集。脚本核对文件 SHA-256、账号消息数、主题覆盖和汇总结果。

```bash
python src/analysis/community_relations/review_messages.py --check
python src/analysis/community_relations/review_messages.py --blind ../a5-review-local
python src/analysis/community_relations/review_messages.py --second ../a5-review-local/blind_review.csv
```

第二人只接收本地盲审表及编码手册，按随机顺序填写 topics 和 reason。部分复核时另存仅包含已完成行的文件。最后一条命令返回标签集合完全一致比例及分歧指纹。原文和上下文仅供本地复核。

## 前端导出

复核结果已由 [`export_cross_participation.py`](../../../src/analysis/community_relations/export_cross_participation.py) 对接为前端 JSON。脚本重建 173 条消息指纹，逐项核对本目录的 `summary.csv`、`communities.csv` 与 A5 社区对表，只输出聚合计数、主题代码和社区证据，不输出消息正文、作者、指纹或判断依据。

```bash
python src/analysis/community_relations/export_cross_participation.py
```

输出写到 `src/frontend/public/data/cross_participation_2024.json`，并由 V5 的跨倾向互动视图读取。`socialism`（左翼非两党）和 `progressive`（低置信进步派候选）保留为方向线索，但不并入两党方向跨阵营对照。

## 回复匹配

[状态](status.json) 中 `direct_replies: null` 表示缺失原生关系。2024 年源文件没有评论、帖子和父节点 ID。尝试连接 Arctic Shift 时请求超时，未取得可核验的新记录。可从同一时期另行取得含父评论的 JSONL，每行包含 id、subreddit、author、created_utc、body、parent_id 和 link_id。

```bash
python src/analysis/community_relations/match_replies.py --comments ../comments.jsonl --output ../matches.json
```

也可用 `--fetch` 代替 `--comments ../comments.jsonl` 从存档按社区和秒级时间窗查询。仅接受社区、作者、时间和原文唯一匹配且父评论存在、帖子相同、时间合理、父作者有效的记录。顶层评论、未命中、歧义与缺失父节点单列。输出仅保存在仓库外。成功匹配的边也只代表样本内的回复，无法据此推断完整互动排名。
