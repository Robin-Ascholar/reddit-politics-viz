s=pd.read_csv(C/'关注份额.csv')
q=pd.read_csv(C/'季度.csv')
a=pd.read_csv(D/'稳定候选.csv')
r=pd.read_csv(D/'代表报道.csv')
html="""<!doctype html><meta charset=utf-8><title>社区议题比较</title>
<style>body{font:15px Microsoft YaHei;margin:3% auto;max-width:1200px;color:#213047}section{display:flex;gap:24px;flex-wrap:wrap}button{width:21px;height:21px;border:1px solid white;padding:0;font-size:10px;cursor:pointer}button:hover{outline:2px solid black}p{line-height:1.7}article{padding:15px;background:#f2f6fb}a{color:#126598}td{padding:4px 10px}small{color:#506078}</style>
<h1>同一议题，哪些话题常一起出现？</h1>
<p>横纵轴均从左上角的 T01 排至 T13。点击任一有色方格查看报道。灰色表示任一社区不足 20 次或对角线。前两图颜色越深，提升度越高。差异图中橙色偏 C，蓝色偏 L。</p>
<section></section><article></article><h2>议题索引</h2>
<script>
const pairs=PAIRS, reports=REPORTS, topics=TOPICS;
function show(p){
 let box=document.querySelector('article');box.replaceChildren()
 function add(s){let e=document.createElement('p');e.textContent=s;box.append(e)}
 add(p.A+' × '+p.B)
 add('D = '+p.D.toFixed(2)+'　95% 区间 '+p.low.toFixed(2)+' 至 '+p.high.toFixed(2)+'　校正 p = '+p.FDR.toPrecision(3))
 for(let g of ['C','L']){
 add(g+'　共现 '+p['n'+g]+' 次　给定前者出现后者 '+(100*p['B_given_A_'+g]).toFixed(1)+'%　Lift '+p['lift'+g].toFixed(2))
 for(let r of reports.filter(r=>r.g==g&&r.A==topics.indexOf(p.A)+1&&r.B==topics.indexOf(p.B)+1)){
 let link=document.createElement('a');link.textContent=r.date+' '+r.source+' #'+r.id+'　';if(/^https?:/.test(r.url))link.href=r.url;link.target='_blank';link.rel='noopener';box.append(link)
 }}}
for(let key of ['liftC','liftL','D']){
 let div=document.createElement('div');document.querySelector('section').append(div);div.innerHTML='<h3>'+key+'</h3>'
 topics.forEach((t,i)=>{
 topics.forEach((u,j)=>{
 let b=document.createElement('button');div.append(b);b.style.background='#edf0f4';b.innerHTML='&nbsp;'
 if(i==j)b.textContent=i+1
 let p=pairs.find(x=>x.A==topics[Math.min(i,j)]&&x.B==topics[Math.max(i,j)])
 if(p){let v=p[key];b.title=t+' / '+u+' · '+v.toFixed(3);b.onclick=()=>show(p);b.style.background='rgba('+(key=='D'&&v>0?'214,91,20':'16,99,159')+','+Math.min(1,.12+Math.abs(v)/(key=='D'?1:2))+')'}
 });div.append(document.createElement('br'))})}
if(pairs.length)show(pairs[0])
</script>"""
(D/'联动矩阵.html').write_text(html.replace('PAIRS',a.to_json(orient='records')).replace('REPORTS',r.to_json(orient='records').replace('<','\\u003c')).replace('TOPICS',s.topic.to_json(orient='values'))+s[['topic','rankC','rankL']].to_html(index=False),encoding='utf8')
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams['font.family']='Microsoft YaHei'
f,ax=plt.subplots(2,1,figsize=(12,10),layout='constrained')
s=s.sort_values('gap')
ax[0].barh(s.topic.str.split("（").str[0],100*s.gap,color=['#17649e' if v<0 else '#d35b18' for v in s.gap])
ax[0].errorbar(100*s.gap,s.topic.str.split("（").str[0],xerr=[100*(s.gap-s.gap_lo),100*(s.gap_hi-s.gap)],fmt='none',ecolor='black')
ax[0].set_title('关注份额差（百分点）及 95% 区间    ← Liberal       Conservative →')
q=q[q[['nC','nL']].min(axis=1)>=30]
ax[1].plot(q.q,q.JSD,label='原始 JSD')
ax[1].plot(q.q,q.equal_mean,label='等量抽样均值')
ax[1].set_xticks(range(0,len(q),4),q.q.iloc[::4],rotation=35)
ax[1].legend()
ax[1].set_title('每侧至少 30 条的季度 · JSD 越高，两社区议题结构差异越大')
f.savefig(C/'关注与演化.png',dpi=150)


