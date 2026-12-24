from pathlib import Path
import pandas as pd,numpy as np
from sklearn.metrics import f1_score,precision_score,recall_score,jaccard_score,cohen_kappa_score
A=Path(__file__).resolve().parent
def truth(f):
 a=pd.read_csv(A/f).set_index('id')
 assert a.标签.notna().all(),'请填完标签列，多个编号用空格隔开，无法覆盖填0'
 return a
def parse(a):
 y=np.zeros((len(a),13),bool)
 for i,s in enumerate(a.标签):
  ids=list(map(int,str(s).split()))
  assert ids==[0] or all(1<=k<=13 for k in ids)
  if ids!=[0]:y[i,np.array(ids)-1]=1
 return y
a=truth('A.csv')
b=truth('B.csv')
print('双人逐标签合并 Kappa',cohen_kappa_score(parse(a.loc[b.index]).ravel(),parse(b).ravel()))
src=(A/'run.py').read_text(encoding='utf-8-sig')
from base import *
P=pd.read_csv(A/'权重.csv').set_index('id').loc[a.index,names].values
exec(src[src.index('rank='):src.index('def counts')])
rows=[]
for subset in ['valid','test']:
 mask=a.split==subset
 y=parse(a[mask])
 for name,l in grid():
  if subset=='test' and name.startswith('M6') and name!=best:continue
  z=l[mask]
  sec=z&(rank[mask]>0)
  rows.append([subset,name,f1_score(y,z,average='micro'),f1_score(y,z,average='macro',zero_division=0),precision_score(y,z,average='micro',zero_division=0),recall_score(y,z,average='micro'),jaccard_score(y,z,average='samples',zero_division=1),z.sum()/len(y),z.any(1).mean(),(sec&y).sum()/sec.sum() if sec.any() else np.nan])
 if subset=='valid':best=max((r for r in rows if r[1].startswith('M6')),key=lambda r:r[2])[1]
save(A,'人工评价',pd.DataFrame(rows,columns='split method microF1 macroF1 precision recall jaccard cardinality coverage secondary_precision'.split()))



