# E2 社区与时间采样实验

本目录使用 Reddit Ideology Database v1（DOI 10.17632/2tdr9sjd83.1，CC BY 4.0）的 all_articles。项目根目录下 reddit-politics-viz/data/course/raw/reddit_ideology_v1/all_articles 需有两个 JSON。在本目录依次运行 python prepare.py、python run.py，依赖 numpy、pandas、scipy、scikit-learn。首次运行读取已校验的课程 ZIP 内同名 JSON，复现脚本直接读解压文件。

沿用 E1 的长度和去重规则，保留 100–5000 个空白分词，合并空白并小写后取 SHA-256，重复只留第一条。先读 Liberal，跨社区重复因而优先归入 Liberal。按 UTC 取 2011–2021，2021 不完整。与 E0 的模板过滤口径有区别。独立按社区×季度分层留出 20%（种子 42），未沿用 E1 的小样本划分。split.csv 中 index0 是源文件从 0 开始的下标，valid=True 是验证集。

训练池统一拟合 F1 单词 TF-IDF（英文停用词、min_df 10、max_df 0.85、上限 50000、对数词频、L2），仅改变 NMF 训练文章。词表和 IDF 仍受自然分布影响。K 固定为 20，随机初始化，统一 35 轮坐标下降，未保证收敛。种子 41、42、43 同时变化抽样和初始化，B1 只变初始化。均为无放回抽样。B6 每年保留 L，C 取两者数量乘积的平方根四舍五入。N 从整个训练池简单随机抽取与 B3 等量文章。counts.csv 按组、种子、季度、社区列出实际数量，季度末位为季号。

summary.csv 为三次均值，runs.csv 为单次结果。C、L 是分社区相对 Frobenius 重构误差。Macro 等权平均，Gap 先逐次取绝对差再平均。越小越好，均非分类错误率。CovC、CovL 为至少主导该社区 1% 验证文章的主题占比。主题词向量先归一化，再固定主题求非负权重，最大权重决定主主题，零权重不计入任何主题。Stability 为三次训练两两按余弦相似度最优一对一匹配后取平均，越大越稳定。topics.csv 给出每次训练每个主题前 12 词，跨模型编号不可直接对齐。覆盖和稳定性不能代替人工语义判断。后续社区份额统计应恢复全量推断。
