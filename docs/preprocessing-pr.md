# preprocess: add audited model inputs and reproducible analysis handoff

## 问题与改动

课程网页正文中存在未展开的搜索模板、严重乱码、重复页面及登录/评论界面残留；仅按非空和长度判断可用性会让这些内容进入模型和用词统计。本次在可追溯的基础包之上增加独立模型输入层，保留所有来源观察及原文，同时对明确噪声实施保守修复或隔离，并提供宽松、推荐、严格三档对照。

课程主体、2024 序列化消息和有界存档样本仍按来源独立处理。每条观察关联原始正文、模型正文及完整重叠分块；相同正文和规范化文章 URL 采用一致的开发/验证/测试分组。新增模型结果回连接口，拒绝重复、未知或尚未聚合的分块预测。

## 实际产物

- 三个已全量生成的 analysis_ready 包：逐记录规则与排除原因、模型分块、分层审核样本、规则与文件校验清单。
- 时间覆盖、长度、来源主机构成、质量规则敏感性等描述分析，附 5 张图与 8 份聚合 CSV。
- 五个配平实验组：同月等量、换种子、月份×主机、同月同样本量来源对照基准、严格质量档；用词以正文出现率统计，不重复计算分块重叠。
- 三个候选事件的前后 7/14/30 天统计，事件当天单列，区分全量、推荐文本和关键词候选分母。
- 39 条真实片段的 AI 辅助复核记录，另有 8 个评论界面定向上下文检查及处理结果。学生本人验收仍待完成。
- 按来源独立的本地 ZIP 交接工具：模型输入、完整观察属性和已知路径/父节点关系；逐文件校验，不将原始大文件或 ZIP 纳入 Git。
- 分析接手说明、个人模块贡献与 AI 使用说明，以及离线回归和全量功能验收。

## 验证与数字

43 项离线测试覆盖基础管线、噪声规则及保留对照、分块完整重构、内容分组、来源配平、事件边界、预测回连和 ZIP 交付。真实快照的 16 个原始文件已核对大小和 SHA-256；三个模型包通过文件、计数、关联和分块语义校验。实验样本可从记录索引重放，来源控制组与参考组每月、每社区样本量一致。

课程共 226010 条来源记录，推荐输入保留 225145 条，对应 224139 个不同模型正文和 801346 个完整分块。2024 消息推荐 419734 条，存档样本推荐 345 条。不同单位和来源不能直接相加当作总样本量。最终数字与限制见[质量与探索报告](../reports/预处理质量与探索性分析.md)。

```bash
python -m pip install -r requirements-analysis.txt
python -m unittest discover -s tests -v
python scripts/check_repository.py --require-data
python -m src.analysis.verify_handoff
python -m pip check
git diff --check
```

CI 使用离线合成输入，不需要下载真实语料或安装绘图库；安装 requirements.txt 即可运行这些测试。绘图环境单独安装 requirements-analysis.txt。工作流安装命令已用引号包住，修正原文件中冒号导致的 YAML 解析错误。普通代码推送继续使用现有仓库权限。`--require-data` 和全量交接验收需本地恢复 Release 快照并生成处理包，步骤见[基础运行说明](../src/preprocessing/README.md)和[分析交接说明](analysis-handoff.md)。

## 限制和后续分工

没有人工金标准，不报告清洗准确率，也不声称完全消除网页残留或语义近重复。缺乏可靠边界的正文/评论混合页仍需人工裁定；课程时间字段含义和采集覆盖仍待提供方确认。原生作者与回复覆盖不足，无法支持完整跨倾向互动排名。

后续主题模型/词嵌入、同话题筛选、情感验证、结果解释及联动视图由分析和前端负责人继续完成。本次静态探索不能替代课程要求的交互发现。本人验收和 AI 辅助复核分别记录，详见[个人模块说明](个人模块交付与AI使用说明.md)。

## 上传分支

在仓库根目录运行，已提交后直接推送现有分支：

```bash
git switch preprocess/data-pipeline
git status --short
git push -u origin preprocess/data-pipeline
```

在 GitHub 创建以 main 为目标的 PR，可采用本文前四节作为描述。代码推送到 preprocess/data-pipeline；合入 main 由 PR 审阅决定。

WSL 直连 GitHub 超时后，可使用本机已验证的 Windows Git 与正在运行的代理：

```bash
task_repo_windows=$(wslpath -m /home/Zepi/reddit-politics-viz)
"/mnt/c/Program Files/Git/cmd/git.exe" \
  -c http.proxy=http://127.0.0.1:7890 \
  -c "safe.directory=$task_repo_windows" \
  -C "$task_repo_windows" push -u origin preprocess/data-pipeline
```

Git 推送同步代码、汇总报告和数据下载清单。三个 ZIP 通过仓库的 [preprocess-2026-12-20-v1.2 Release](https://github.com/Robin-Ascholar/reddit-politics-viz/releases/tag/preprocess-2026-12-20-v1.2) 单独提供，分析同学下载后按[交接说明](analysis-handoff.md)校验和解压。
