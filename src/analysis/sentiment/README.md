# A2 新闻用词倾向
[分析报告和汇总表](../../../reports/A2/README.md) · [独立页面](../../frontend/public/news-tone.html)

复算需要本地课程原始数据与 A1 frozen_v1 目录（记录索引.csv、标签.csv）。安装 pandas、numpy、scipy、matplotlib、vaderSentiment==3.3.2 和仓库依赖。将环境变量 A1_DIR 指向该目录，在空白工作目录依次运行本目录的 prepare.py 和 compare.py。更换词典时使用新缓存。输出正式V4.csv 和各统计表。页面内嵌本次快照，不随复算自动更新。
