# AI 辅助对照复核

从[预处理交付包](https://github.com/Robin-Ascholar/reddit-politics-viz/tree/6ec583e48097c01e0c1d1f07bdeaf0ec8cbed61b/主题发现人工标注交付包)复制已填写的 A.csv、B.csv 到本目录。两批标签来自同一 AI 助手，不能作为独立人工真值。

从完整实验目录补齐 E4 的 frozen_v1 下原始盲标表 A.csv、B.csv、权重.csv、标签.csv、记录索引.csv。保留原始盲标表用于核对非标签字段。仓库仅保留汇总数据和脚本。

安装 numpy、pandas、scikit-learn 后，按总报告顺序运行评分和核验脚本。评分会重新生成 AI辅助对照.csv。核验依赖 Python 默认启用的断言。
