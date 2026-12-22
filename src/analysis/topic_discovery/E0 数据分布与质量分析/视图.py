import csv,os
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
def read(name):
    return list(csv.DictReader(open(name+'.csv',encoding='utf-8-sig')))
a=read('年度分布')
m=read('月份分布')
html="""<!doctype html><meta charset=utf-8><title>E0 | 样本覆盖</title><style>body{max-width:1040px;margin:40px auto;font:16px system-ui;color:#17334a}table{width:100%;text-align:center;border-spacing:4px}td{padding:6px;background:#f2f5f7;font-variant-numeric:tabular-nums}b{color:#05796c}select{font:inherit}h2{margin-top:36px}</style>
<h1>两个社区在哪些月份可以比较？</h1>
<p>每格显示两社区中较少的一方有多少篇有效去重文章。悬停查看双方数量。2021 年 8 月仅覆盖至 10 日。</p>
<p>两边各至少 <select onchange="paint(this.value)"><option>50<option selected>100<option>150<option>200</select> 篇　<b>绿色达标</b>　浅橙色不足　灰色为单侧或双方无样本　空白超出时间范围</p><table><tr><th>UTC"""+''.join(f'<th>{i}月' for i in range(1,13))
for r in a:
    y=r['年度']
    html+=f'<tr><th>{y}'
    for i in range(1,13):
        for x in m:
            if x['月份']==f'{y}-{i:02}':
                l,c=[int(x['去重'+k]) for k in ['Liberal','Conservative']]
                html+=f'<td data-n="{min(l,c)}" title="Liberal {l} · Conservative {c}">{min(l,c)}'

        if not any(x['月份']==f'{y}-{i:02}' for x in m):html+='<th>'
html+='</table><h2>年度记录与保留篇数</h2><table><tr>'+''.join('<th>'+k for k in a[0] if not k.startswith('双方'))
for r in a:
    html+='<tr>'+''.join('<td>'+(f'{float(v):.2f}' if k=='数量比' and v else v or '—') for k,v in r.items() if not k.startswith('双方'))
html+="""</table><p>数量比为去重后的 Conservative ÷ Liberal。每社区相同正文仅计最早一次，正文至少 100 词并通过模板筛查。</p><script>function paint(t){document.querySelectorAll('[data-n]').forEach(e=>{let n=+e.dataset.n;e.style.background=n>=t?'#b6e5d7':n?'#ffe4c4':'#eee'})}paint(100)</script>"""
Path('样本覆盖.html').write_text(html,encoding='utf8')

