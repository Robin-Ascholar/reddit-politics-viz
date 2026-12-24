import pandas as pd
from pathlib import Path
r=pd.read_csv('runs.csv')
s=pd.read_csv('summary.csv',index_col=0)
assert len(r)==21 and len(s)==7 and len(pd.read_csv('topics.csv'))==420
labels=['全量自然分布','全局 1∶1','年度 1∶1','季度 1∶1','年度 2∶1','年度平方根比例','等量自然随机']
rows=''
for (b,x),label in zip(s.iterrows(),labels):
 rows+=f'<tr><th>{b}　{label}</th><td>{x.nC+x.nL:,.0f}</td>'+''.join(f'<td>{v:.5f}</td>' for v in x.iloc[2:6])+f'<td>{x.CovC:.1%} / {x.CovL:.1%}</td><td>{x.Stability:.4f}</td></tr>'
body=f"""<!doctype html><html lang=zh-CN><meta charset=utf-8><title>E2 社区与时间采样实验</title>
<style>body{{font:16px/1.8 'Microsoft YaHei',sans-serif;color:#173449;margin:4% auto;padding:0 3%;max-width:1120px}}h2,b{{color:#006e66}}section{{background:#edf7f5;padding:16px 22px;border-left:4px solid #008679}}table{{width:100%;font-size:14px;font-variant-numeric:tabular-nums;border-collapse:collapse;white-space:nowrap}}td,th{{padding:9px;text-align:right;border-bottom:1px solid #dae4ec}}th:first-child{{text-align:left}}thead{{background:#173449;color:white}}tbody tr:nth-child(5){{background:#def4ee}}div{{overflow:auto}}@media print{{body{{font-size:12px}}table{{font-size:10px}}td,th{{padding:4px}}}}</style>
<b>主题发现　/　E2　　2011–2021</b><h1>社区比例如何影响共享主题模型？</h1>
<section>建议 E3 以 <b>B5 年度 2∶1</b> 作为兼顾时间控制和稳定性的起点，以 B2 作为平均误差对照。B5 每年抽取两篇 Conservative 对应一篇 Liberal，保留全部 17,421 篇 Liberal 训练文章。若研究要求每个季度两边数量完全相同，可改用 B4。</section>
<h2>01　同一批文章，七种训练方式</h2>
<p>课程原始版共 226,010 条。沿用 E1 长度与去重规则并限定年份后，保留 218,726 篇。按社区和季度分层随机留出 43,746 篇验证文章（C 保守社区 39,392 篇，L 自由社区 4,354 篇），其余 174,980 篇供抽样。训练池 C 与 L 的比例从 2011 年的 2.8∶1 到 2020 年的 29.0∶1，单纯全局均衡仍可能让两边集中于不同年份。</p>
<div><table><thead><tr><th>训练策略</th><th>篇数</th><th>C 误差</th><th>L 误差</th><th>等权平均 ↓</th><th>绝对差 ↓</th><th>覆盖 C / L ↑</th><th>稳定性 ↑</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>每行是三次训练的均值。误差衡量用 20 个主题还原文章词权重时剩余的相对偏差，越低越好，不能解读成分类错误率。等权平均让两个社区各占一半。绝对差只看两边相差多远，需结合两列误差判断哪边受益。</p>
<h2>02　如何理解结果</h2>
<p><b>自然分布更偏向 C。</b> 全量模型中 L 的误差比 C 高 {s.loc['B1','L']-s.loc['B1','C']:.5f}。固定 34,842 篇比较 N 与 B2，改为全局均衡后 L 误差下降 0.01606，C 上升 0.00512，平均下降 0.00547。可见相同规模下改变比例也会影响结果。均衡后误差较低的一方转为 L，因此 1∶1 并不保证误差接近。</p>
<p><b>更细的时间控制没有改善平均误差。</b> B2、B3、B4 的平均误差相差不到 0.00052。B4 能严格对齐季度，但三次重复不足以证明微小差异具有统计显著性。B5 比 B2 的平均误差高 0.00098，差距缩小约 35%，稳定性从 0.835 提高到 0.890。B6 进一步缩小差距，但 L 覆盖和稳定性低于 B5。B5、B6 也增加了训练量，不能将收益全部归因于比例。</p>
<p><b>还要检查主题内容。</b> B3 种子 41 中，clinton、sanders、primary 指向初选，nexstar、fax、tel 则提示网页页脚残留。模板也能被准确重构。建议对入选策略用 E1 选定特征复核，再用于正式分析。后续计算社区份额时应恢复全量合格文章。</p>
<h2>03　复现口径与边界</h2>
<p>数据来自 Reddit Ideology Database v1（DOI 10.17632/2tdr9sjd83.1，CC BY 4.0）。保留 100–5000 词正文，合并空白并转小写后按 SHA-256 去重，先读 L，跨社区重复优先归 L。2021 为不完整年度。与 E0 模板过滤不同，独立划分数据，不能直接与 E1 分数横比。</p>
<p>固定 F1 英文停用词单词 TF-IDF，训练池拟合 5 万词，min_df 10、max_df 0.85、对数词频、L2 归一化。自然分布仍影响词表。无放回抽样，B6 每年保留 L 并抽取约 √(C×L) 篇 C。划分种子 42，训练种子 41、42、43。NMF 随机初始化，统一 35 轮坐标下降，未保证收敛。</p>
<p>误差为 ‖X−WH‖F / ‖X‖F。主题词向量归一化后固定求验证权重。覆盖率统计主导该社区至少 1% 验证文章的主题占比。稳定性为三次模型两两最优匹配主题后的平均余弦相似度，同时受抽样与初始化影响，全量组仅改变初始化。</p>
<p>实验目录中依次运行 prepare.py 和 run.py。split.csv 保存原文索引和划分，counts.csv 保存季度数量，runs.csv 保存单次指标，summary.csv 保存均值，topics.csv 保存每个主题前 12 词。</p></html>"""
Path('../交付文档/E2 社区与时间采样实验报告.html').write_text(body,encoding='utf8')
