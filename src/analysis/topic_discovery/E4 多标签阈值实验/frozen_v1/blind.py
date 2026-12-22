from base import *
d,W=joblib.load(A/'full.pkl')
data=meta.assign(正文=docs+val+test,id=meta.sha256.map(d.drop_duplicates('hash').set_index('hash').id))
rng=np.random.default_rng(42)
ids=[]
for _,a in data.query("set!='train'").groupby(['community','set']):
 a=a.assign(n=a.正文.str.split().str.len()).sort_values(['year','n'])
 ids.extend(rng.choice(x) for x in np.array_split(a.index,75))
lab=data.loc[ids,['id','set','community','正文']].rename(columns={'set':'split'})
lab['标签']=None
for f,t in [('A',lab),('B',lab.groupby(['split','community']).sample(15,random_state=42))]:
 if not (A/(f+'.csv')).exists():save(A,f,t)
from sklearn.metrics import pairwise_distances
rows=[]
for subset,ss in [('valid',val),('test',test)]:
 X=v.transform(ss)
 Y=m.transform(X)
 Z=m.components_
 err=np.sqrt(1+(((Y.T@Y)*(Z@Z.T)).sum()-2*(Y*(X@Z.T)).sum())/X.multiply(X).sum())
 z=normalize(Y*np.linalg.norm(Z,axis=1),norm='l1')@R
 rows.append([subset,len(ss),err,z.sum(1).mean(),(z.sum(1)==0).sum()])
save(A,'留出集检查',pd.DataFrame(rows,columns='split n relative_error retained zero'.split()))
