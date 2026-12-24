from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score,precision_score,recall_score

out=Path(__file__).resolve().parent
root=out.parents[1]
def frozen(i):
    return next(root.glob(f'E{i} */frozen_v1'))
def load(folder,name):
    return pd.read_csv(folder/(name+'.csv')).set_index('id',verify_integrity=True)

w=load(frozen(4),'权重')
l=load(frozen(4),'标签')
assert w.index.equals(l.index) and w.columns[:13].equals(l.columns[:13])
p=w.iloc[:,:13].to_numpy()
z=(p>=.15)&(p>=.4*p.max(1,keepdims=True))&((-p).argsort().argsort()<3)
assert np.array_equal(z,l.iloc[:,:13].values)
print(len(z),z.any(1).mean(),z.sum(1).mean())
for name,n in [('A',300),('B',60)]:
    df=load(out,name)
    assert len(df)==n and df.标签.notna().all()
    assert df.drop(columns='标签').equals(load(frozen(4),name).drop(columns='标签'))
a=load(out,'A')
assert a.split.value_counts().to_dict()=={'valid':150,'test':150}
t=a[a.split=='test']
y=np.array([[str(k) in s.split() for k in range(1,14)] for s in t.标签])
pred=l.loc[t.index].iloc[:,:13].values
scores=pd.read_csv(out/'AI辅助对照.csv')
r=scores[(scores.split=='test')&(scores.method=='M6_0.15_0.4_3')].iloc[0]
for key,fn in [('microF1',f1_score),('precision',precision_score),('recall',recall_score)]:
    assert np.isclose(fn(y,pred,average='micro'),r[key])
pairs=pd.read_csv(frozen(7)/'稳定候选.csv')
print(len(pairs),(pairs.FDR<.05).sum(),len(pd.read_csv(frozen(7)/'低支持.csv')))
shares=pd.read_csv(frozen(4)/'记录索引.csv',usecols=['id'])
counts=l.loc[shares.id].iloc[:,:13].sum(axis=1)
print(len(counts),counts.mean(),(counts>0).mean(),(counts>1).mean())
assert len(counts)==220832 and len(z)==219851
assert (len(pairs),(pairs.FDR<.05).sum())==(74,41)
