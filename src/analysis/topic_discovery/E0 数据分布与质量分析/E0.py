from pathlib import Path
import os,sys,json,hashlib,zipfile,shutil
import pandas as pd
os.chdir(Path(__file__).resolve().parent)
root=Path('../../../reddit-politics-viz')
sys.path.insert(0,str(root/'scripts'))
from inspect_course import iter_records,SOURCE,DEST
def save(df,name):
    df.to_csv(name+'.csv',encoding='utf-8-sig',index=False,float_format='%.6f')
rows=[]
for meta in json.loads((SOURCE/'manifest.json').read_text())['files'][:2]:
    p=root/meta['path']
    if not p.exists():
        with zipfile.ZipFile('course.zip') as z:
            p.parent.mkdir(exist_ok=True)
            with z.open(meta['path']) as f,p.open('xb') as out: shutil.copyfileobj(f,out)
    with p.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==meta['sha256']
    for i,r in enumerate(iter_records(p)):
        words=r['articles'].split()
        t=' '.join(words).casefold()
        hits=sum(s in t for s in ['enable javascript','access denied','verify you are human','are you a robot','accept all cookies','cookie preferences','privacy policy','terms of use','all rights reserved','subscribe to continue','sign in to continue','manage your consent','forgot your password'])
        block=t.startswith(('access denied','please enable javascript','verify you are human','are you a robot','just a moment...'))
        rows.append((p.stem,i,r['created_utc'],r['url_domain'].strip().lower().removeprefix('www.'),len(words),hashlib.sha256(t.encode()).hexdigest(),hits,block))
    print(p.stem,len(rows),flush=True)
d=pd.DataFrame(rows,columns='社区 原数组下标 UTC秒 来源 词数 正文指纹 提示种类 拦截开头'.split()).sort_values(['UTC秒','原数组下标'])
dt=pd.to_datetime(d.UTC秒,unit='s',utc=True)
d['月份']=dt.dt.strftime('%Y-%m')
d['季度']=dt.dt.year.astype(str)+'Q'+dt.dt.quarter.astype(str)
d['年度']=d.月份.str[:4]
d['疑似模板']=(d.提示种类>=2)|d.拦截开头
d['排除模板']=d.拦截开头|((d.提示种类>=3)&(d.词数<300))
d['有效']=(d.词数>=100)&~d.排除模板
d['首篇']=d.有效&~d.duplicated(['社区','正文指纹','有效'])
u=d[d.首篇]
shared=set(u[u.社区=='Liberal'].正文指纹)&set(u[u.社区=='Conservative'].正文指纹)
d['跨社区共有']=d.正文指纹.isin(shared)
save(d,'记录索引')
print(dt.min(),dt.max(),len(shared),u.正文指纹.nunique())
summary=[]
sources=[]
for c,g in d.groupby('社区'):
    w=g.词数
    v=g[g.首篇]
    n=v.来源.value_counts()
    print(n.head(10))
    for s,count in n.items():sources.append([c,s,count,count/len(v)])
    summary.append(dict(社区=c,总量=len(g),空正文=sum(w==0),短文=sum(w.between(1,99)),疑似模板=g.疑似模板.sum(),另排模板=sum(g.排除模板&(w>=100)),有效=g.有效.sum(),去重=len(v),重复率=1-len(v)/g.有效.sum(),共有=len(shared),共有率=len(shared)/len(v),来源数=len(n),前十占比=n.head(10).sum()/len(v),HHI=((n/len(v))**2).sum(),均值=w.mean(),**{'P'+str(q):w.quantile(q/100) for q in [5,25,50,75,95]}))
save(pd.DataFrame(summary),'社区概况')
save(pd.DataFrame(sources,columns=['社区','来源','篇数','份额']),'来源排名')
for k,f in zip(['月份','季度','年度'],['M','Q','Y']):
    a=pd.DataFrame(index=pd.period_range(dt.min().date(),dt.max().date(),freq=f).astype(str))
    for label,x in [('原始',d),('有效',d[d.有效]),('去重',u)]:
        a=a.join(x.groupby([k,'社区']).size().unstack().add_prefix(label))
    a=a.fillna(0).astype(int)
    if k=='月份':
        b=pd.read_csv(DEST/'monthly_counts.csv',index_col=0)
        for c in ['Liberal','Conservative']:assert (a['原始'+c]==b[c].reindex(a.index,fill_value=0)).all()
    a['数量比']=a.去重Conservative/a.去重Liberal.replace(0,float('nan'))
    for n in [50,100,150,200]:a[f'双方至少{n}']=a[['去重Liberal','去重Conservative']].min(axis=1)>=n
    save(a.rename_axis(k).reset_index(),k+'分布')
    print(k,a.loc['2011':'2020Z'].iloc[:,-4:].sum())


