import pandas as pd
from pathlib import Path
data=pd.concat([pd.read_csv('results.csv'),pd.read_csv('clean/results.csv').assign(group=lambda d:'clean/'+d.group)])
test=pd.read_csv('clean/test_metrics.csv')
a=pd.concat([data,test])
a['media']=[6,5,8,6,6,6,6,7,6,6]+[0]*11
a.columns='组别 最大词组长度 最少篇数 停用词级别 词表大小 一致性 下界 上界 多样性 覆盖率 来源复核 拟合秒 峰值MiB 迭代数'.split()
a.loc[a['组别']=='test',['拟合秒','峰值MiB']]=float('nan')
html="""<!doctype html><meta charset=utf-8><title>E1 文本特征选择</title><style>body{max-width:1250px;margin:40px auto;padding:0 20px;color:#173449;font:16px/1.7 'Microsoft YaHei',sans-serif}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:7px;text-align:left;border:0;border-bottom:1px solid #dae7ea}th{background:#145665;color:white}tr:nth-child(even){background:#f0f6f7}summary{cursor:pointer;font-weight:bold;padding:12px 0}details{border-bottom:1px solid #cbdde1}pre{font:inherit;white-space:pre-wrap}section{overflow:auto}</style><h1>E1 · 文本特征选择实验</h1>"""
html+='<pre>'+Path('结论.md').read_text(encoding='utf-8-sig')+'</pre><h2>各组指标</h2><section>'+a.round(4).to_html(index=False,na_rep='—')+'</section><h2>展开查看各组 20 个主题</h2>'
for g in data.group:
 t=pd.read_csv(g+'_topics.csv')
 t.columns=['编号','一致性','媒体词数','前十关键词']
 html+=f'<details><summary>{g}</summary>'+t.round(4).to_html(index=False)+'</details>'
Path('实验报告.html').write_text(html,encoding='utf8')

