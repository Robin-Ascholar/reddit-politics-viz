from base import *
rng=np.random.default_rng(42)
ref=project(docs+val)@R
assert np.allclose(100*ref.sum(0)/ref.sum(),mapping['总体%'],atol=.00006)
save(A,'映射',mapping)
d,W=joblib.load(A/'full.pkl')
W=W@R
save(A,'记录索引',d)
save(A,'权重',pd.DataFrame(W,columns=names).assign(id=np.arange(len(W)),retained=W.sum(1)))
P=W[d.id]
rank=(-P).argsort().argsort()
def labels(t=.15,a=.4,k=3):
 return (P>0)&(P>=t)&(P>=a*P.max(1,keepdims=True))&(rank<k)
L=labels()
methods={**{f'M{k}':labels(0,0,k) for k in (1,2,3)},'M4':labels(.15,0,K),'M5':labels(0,.4,K),'M7':(np.take_along_axis(np.cumsum(-np.sort(-P),axis=1),rank,axis=1)-P<.8*P.sum(1,keepdims=True))&(P>0)}
def grid():
 yield from methods.items()
 for t in [.05,.1,.15,.2]:
  for a in [.3,.4,.5,.6]:
   for k in [2,3,4]:yield f'M6_{t}_{a}_{k}',labels(t,a,k)
groups=[np.flatnonzero(d.g==g) for g in 'CL']
def counts(l):
 return np.array([x.T@x for x in (l[i].astype(float) for i in groups)])
def diff(c,n):
 h=c.diagonal(axis1=-2,axis2=-1)
 with np.errstate(all='ignore'):
  lift=c*np.asarray(n)[:,None,None]/h[:,:,None]/h[:,None,:]
  return lift,np.log2(lift[0]/lift[1])
N=list(map(len,groups))
base=counts(L)
lift,delta=diff(base,N)
ok=np.triu(base.min(0)>=20,1)
stats=[]
for name,l in grid():
 for split in ['valid','test','all']:
  if split=='all':z=l
  else:
   ids=d.drop_duplicates('hash').query('split==@split').index
   z=l[ids]
   assert len(z)==660
  stats.append([split,name,z.sum()/len(z),z.any(1).mean(),(z.sum(1)>=2).mean()])
save(A,'分集比较',pd.DataFrame(stats,columns='split method cardinality coverage multi'.split()))
stats=[]
for name,l in grid():
 c=counts(l)
 z=diff(c,N)[1]
 mask=ok&np.triu(c.min(0)>=20,1)
 stats.append([name,l.sum()/len(l),l.any(1).mean(),(l.sum(1)>=2).mean(),np.triu(c.min(0)>=20,1).sum(),mask.sum(),np.corrcoef(z[mask],delta[mask])[0,1] if mask.sum()>1 else np.nan])
res=pd.DataFrame(stats,columns='method cardinality coverage multi supported shared correlation'.split())
save(A,'阈值比较',res)
save(B,'R3',res)
save(A,'标签',pd.DataFrame(L.astype(int),columns=names).assign(id=d.id,primary=np.where(P.sum(1)>0,P.argmax(1)+1,0)).drop_duplicates('id'))
print(N,ok.sum(),flush=True)

for folder,file in [(B,'sources.py'),(C,'analysis.py'),(D,'analysis.py'),(D,'view.py')]:
 exec(compile((folder/file).read_text(encoding='utf-8-sig'),file,'exec'))

