# preprocess: add source-separated data preparation and validation

## 改动

新增三条离线预处理管线，将课程新闻正文、2024 序列化对话和有界存档样本分别转换为带来源、身份方法、质量标记和时间信息的 Parquet 数据包。相同正文用 document_id 关联，保留各社区的来源记录；对话路径保留每次消息出现；原生评论只解析实际取得的父节点。

处理前验证输入大小和 SHA-256，在临时目录生成输出并校验后发布。附带质量统计、报告生成、运行说明和失败/缺失输入处理。同步根 README、协作说明、数据接口和 CI。

## 数据与接口

- `course_reddit_ideology_v1`：原始版两社区记录，不读取或累加平衡/标注版。
- `supplementary_binghamton_2024_election_qualified_2024_07_to_11`：读取已登记合格子集，或从固定原文件严格过滤。
- `supplementary_arctic_shift_probes`：仅处理成功查询，保留查询出现、失败与有界采样信息。
- 补充 `message` 类型表示无法可靠判定帖子/评论的序列化消息；前端接入需协商类型，不强制改为 comment。
- 原文、缺失值、负分、来源和计数单位保留；不填造主题、情感、政治标签或缺失回复关系。

## 验证

```bash
python -m unittest discover -s tests -v
python scripts/check_repository.py
git diff --check
```

离线测试覆盖三条管线及主要异常/边界情形；真实输入和全量执行范围见[预处理交付说明](../reports/预处理交付说明.md)。生成数据和原始大文件不进入本 PR。

18 项离线测试、仓库结构检查和 diff 格式检查通过。2024 真实 Parquet 已校验并完整处理：173471 条合格路径、818542 次消息出现、421310 个消息代理、416240 个清洗正文指纹；所有输出通过发布前验证。具体统计见[2024 质量报告](../reports/2024补充预处理质量报告.md)。课程主体与存档样本尚未取得完整本地输入，不声称已完成其全量数据验证。

## 尚未解决

课程全量运行依赖采集同学传输原始 JSON，或源站恢复可下载；不能把合成数据测试当作课程全量质量报告。第三个必答问题仍需要充分的原生作者/回复数据。主题、情感模型及前端真实数据 loader 不在此 PR 中。

## 本地提交和上传

从仓库根目录运行；任务分支已创建，提交前可先检查 diff：

```bash
git switch preprocess/data-pipeline
git status --short
git diff
python -m unittest discover -s tests -v
python scripts/check_repository.py
git diff --check
git add .github/workflows/checks.yml Makefile README.md docs/collaboration.md docs/data-contract.md docs/preprocessing-pr.md data/processed/README.md src/preprocessing tests/test_preprocessing.py reports/README.md reports/预处理交付说明.md reports/2024补充预处理质量报告.md
git commit -m "preprocess: add source-separated preprocessing and validation"
git push -u origin preprocess/data-pipeline
```

推送后在 GitHub 创建以 main 为目标的 PR，可使用本文前四节作为描述。不要强制推送 main，不要把真实数据、.venv 或处理结果强制加入 Git。推送需要 GitHub 账号已认证且具备写入权限；生成 SSH 密钥文件本身不代表认证完成。
