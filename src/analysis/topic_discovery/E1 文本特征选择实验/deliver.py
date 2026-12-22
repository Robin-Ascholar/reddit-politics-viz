from pathlib import Path
import pandas as pd
html=Path('实验报告.html').read_text(encoding='utf8')
topics=pd.read_csv('clean/S2_topics.csv')
topics['中文解读']='口语表达 税收与收入 民调与选民 联邦调查 最高法院与司法 战争与国际局势 军事与伊朗 国会与两党 新冠疫情 医疗保险 企业与商业 民主党候选人竞选 堕胎与女性权益 种族议题 气候变化 移民与边境 特朗普与拜登 警察与执法 枪支管控 学校与教育'.split()
t=topics[['topic','中文解读','npmi','terms']]
t.columns=['编号','中文解读','一致性','模型前十词']
html=html.replace('</style>','@media print{body{font-size:11pt}table{font-size:8pt}tr{break-inside:avoid}details{display:none}} </style>').replace('<pre>','''<p>主题发现研究 · Reddit Liberal 与 Conservative 社区</p>
<h2>选型结论与证据</h2><pre>''',1).replace('<h2>各组指标','''<h2>推荐配置的独立测试</h2>
<p>测试集 NPMI 为 <b>0.2912</b>，主题多样性为 <b>95.5%</b>，有效覆盖率为 <b>99.85%</b>。验证集上 S2 的 NPMI 为 0.3053，S4 为 0.3106。选择 S2 是为了保留候选人身份，便于后续追踪具体政治事件。</p>
<h2>推荐模型识别出的主题</h2><p>中文名称依据关键词概括。主题 1 以口语表达为主，主题 17 主要体现人物身份，后续需要抽查原文。</p>'''+t.round(4).to_html(index=False)+'''<h2>实验分组与读表说明</h2>
<p>每轮先比较 F1–F6，再固定验证集一致性最高的特征配置，依次比较 S1 英语通用停用词、S2 增删新闻模板词、S3 再删媒体词、S4 再删高频政治人物姓名。原始轮选中 F4，清理轮选中 F3。共拟合 20 次。最大词组长度 2 表示同时保留单词和双词组合。来源复核列为品牌主导主题数。</p>
<h2>各组指标''').replace('S2 增删','S2 加删')
import html as h
html+='<h2>方法、数据来源与复现</h2><pre>'+h.escape(Path('README.md').read_text(encoding='utf-8-sig').replace('# 复现 E1','脚本目录为主题发现下的 E1 文本特征选择实验。以下操作均从该目录开始。').replace('在本目录','在脚本目录'))+'</pre><p>本轮仅用于筛选。后续 E2 应核对 E0 正文索引及分组，训练规模变化后重新验证频次阈值。K=20 仅用于控制变量，最终主题数由 E3 决定。</p>'
assert html.count('<details>')==20 and '0.2912' in html and '气候变化' in html
Path('../交付文档/E1 文本特征选择实验报告.html').write_text(html.replace('S2 加删新闻模板词','S2 在 S1 基础上删除新闻模板词'),encoding='utf8')
