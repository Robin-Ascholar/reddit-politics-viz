from prepare import *
from scipy.sparse import csr_matrix
from scipy.spatial.distance import jensenshannon
import matplotlib.pyplot as plt
prefix=sys.argv[1] if len(sys.argv)>1 else '正式'
r=index()
p=pd.read_csv(prefix+'V4.csv',usecols=['docId','hash','sentiment'])
r=r.merge(p,on=['docId','hash'],validate='1:1')
assert len(r)==220832
labels=['negative','neutral','positive']
assert r.sentiment.dropna().isin(labels).all()
t=pd.read_csv(D/'标签.csv').set_index('id').iloc[:,:13]
t.columns=[s[:3] for s in t]
assert len(t)==219851 and t.index.is_unique
r['topics']=r.id.map(t.apply(lambda x:' '.join(x.index[x==1]),axis=1))
assert r.topics.notna().all()
save(r[['docId','g','date','source','topics','url','sentiment']],prefix+'联动')
r=r.dropna(subset=['sentiment']).copy()
r['neg']=r.sentiment.eq('negative').astype(float)
x=r.assign(topic=r.topics.str.split()).explode('topic').dropna(subset=['topic'])
x=pd.concat([r.assign(topic='ALL'),x],ignore_index=True)
def counts(z,k):
 a=z.groupby(k+['sentiment']).size().unstack(fill_value=0).reindex(columns=labels,fill_value=0)
 a['n']=a.sum(axis=1)
 for l in labels:a[l+'_pct']=100*a[l]/a.n
 return a.reset_index()
save(counts(x,['topic','g']),prefix+'分布')
a=counts(x,['topic','q','g'])
a['eligible']=a.groupby(['topic','q']).n.transform('min').ge(30)&a.groupby(['topic','q']).n.transform('size').eq(2)
save(a,prefix+'季度')
z=x.merge(a[a.eligible][['topic','q','g']])
# one shared multinomial draw per replicate across all contrasts
N=219851
def design(d,keys):
 b=d.groupby(keys+['g']).neg.agg(['size','sum']).unstack()
 b=b.dropna()
 u=b.stack(level=1,future_stack=True).reset_index()
 y=d.merge(u[keys+['g']].assign(row=np.arange(len(u))))
 M=csr_matrix((np.ones(len(y)),(y.row,y.id)),shape=(len(u),N))
 H=csr_matrix((y.neg,(y.row,y.id)),shape=M.shape)
 return b,M,H
def pool(v,key):
 return pd.DataFrame(v,index=key).groupby(level=list(range(key.nlevels))).mean()
def calc(b,M,H,w):
 n=M@w
 with np.errstate(invalid='ignore'):
  f=100*(H@w)/n
 return f[::2]-f[1::2]
ds=[design(z,['topic','q']),design(z[z.source!=''],['topic','q','source'])]
events=[]
for day in ['2016-11-08','2020-11-03']:
 delta=(pd.to_datetime(x.date)-pd.Timestamp(day)).dt.days
 e=x[delta.between(-28,27)].copy()
 e['year']=day[:4]
 e['phase']=np.where(delta[e.index]<0,'before','after')
 events.append(e)
e=pd.concat(events)
save(counts(e,['year','phase','topic','g']),prefix+'事件分布')
js=[]
for k,v in e[e.topic!='ALL'].groupby(['year','phase']):
 c=pd.crosstab(v.g,v.topic)
 js.append([*k,jensenshannon(*c.values,base=2)**2])
save(pd.DataFrame(js,columns=['year','phase','JSD2']),prefix+'议题距离')
ds.append(design(e,['year','topic','phase']))
rng=np.random.default_rng(2026)
out=[[] for _ in ds]
for i in range(0,500,10):
 w=np.column_stack([np.bincount(rng.integers(N,size=N),minlength=N) for _ in range(10)]).astype(float)
 for o,d in zip(out,ds):o.append(calc(*d,w))
def report(f,name):
 a=f.iloc[:,1:]
 s=pd.DataFrame(dict(gap=f.iloc[:,0],lo=a.quantile(.025,axis=1),hi=a.quantile(.975,axis=1),B=a.count(axis=1)))
 save(s.reset_index(),prefix+name)
 return s
fig,ax=plt.subplots(figsize=(8,6))
for i,((b,M,H),o) in enumerate(zip(ds,out)):
 f=pd.DataFrame(np.column_stack([calc(b,M,H,np.ones(N)),*o]),index=b.index)
 if i==2:
  f=f[b['size'].min(axis=1)>=30]
  report(f.xs('after',level=2)-f.xs('before',level=2),'事件变化')
  continue
 if i:
  save(b['size'].groupby(level=[0,1]).sum().assign(sources=b.groupby(level=[0,1]).size()).reset_index(),prefix+'共同来源保留')
  f=f.groupby(level=[0,1]).mean()
 report(f,['季度差','来源季度差'][i])
 s=report(f.groupby(level=0).mean(),['共同季度','来源等权'][i])
 y=np.arange(len(s))+i*.24
 color=['#17677a','#c45825'][i]
 ax.hlines(y,s.lo,s.hi,color=color)
 ax.scatter(s.gap,y,color=color,label=['Quarter balanced','Shared sources'][i])
 ax.set_yticks(np.arange(len(s))+.12,s.index)
ax.axvline(0,color='gray',ls=':')
ax.legend()
ax.set_title(prefix.replace('探索','Exploratory lexical proxy').replace('正式','Lexical proxy')+' | C minus L (pp), 95% bootstrap')
fig.tight_layout()
fig.savefig(prefix+'差距.png',dpi=170)
