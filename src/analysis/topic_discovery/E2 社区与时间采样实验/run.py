import os,time,itertools
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import numpy as np,pandas as pd
from scipy.sparse import load_npz
from scipy.optimize import linear_sum_assignment
from sklearn.preprocessing import normalize
from sklearn.decomposition import NMF,non_negative_factorization
from pathlib import Path
while not Path('words.npy').exists():time.sleep(5)
d=pd.read_csv('split.csv')
t=d[~d.valid].reset_index(drop=True)
X,V=map(load_npz,['train.npz','valid.npz'])
words=np.load('words.npy')
val=[V[(d.c[d.valid]==c).values] for c in 'CL']
def draw(b,seed):
 rng=np.random.default_rng(seed)
 if b=='B1':return np.arange(len(t))
 if b=='N':return rng.choice(len(t),len(draw('B3',seed)),replace=False)
 groups=[(0,t)] if b=='B2' else t.groupby('quarter' if b=='B4' else 'year')
 ids=[]
 for _,g in groups:
  C,L=[g.index[g.c==c].values for c in 'CL']
  n=min(len(L),len(C)//(2 if b=='B5' else 1))
  m={'B5':2*n,'B6':round(np.sqrt(len(C)*n))}.get(b,n)
  ids.extend(rng.choice(C,m,replace=False))
  ids.extend(rng.choice(L,n,replace=False))
 return np.sort(ids)
def score(A,H):
 W=non_negative_factorization(A,H=H,update_H=False,n_components=20,max_iter=100)[0]
 norm=np.sum(A.data**2,dtype=float)
 err=np.sqrt(1+(np.sum((W@(H@H.T))*W,dtype=float)-2*np.sum((A@H.T)*W,dtype=float))/norm)
 cov=np.mean(np.bincount(W[W.sum(1)>0].argmax(1),minlength=20)>=len(W)*.01)
 return err,cov
rows=[];tops=[];counts=[]
for b in ['B3','B4','B2','N','B5','B6','B1']:
 hs=[]
 for seed in (41,42,43):
  ids=draw(b,seed)
  g=t.iloc[ids]
  assert len(set(ids))==len(ids)
  counts.append(g.groupby(['quarter','c']).size().rename('n').reset_index().assign(group=b,seed=seed))
  model=NMF(n_components=20,init='random',random_state=seed,max_iter=35,tol=0)
  model.fit(X if b=='B1' else X[ids])
  H=normalize(model.components_)
  hs.append(H)
  for j,h in enumerate(H):tops.append((b,seed,j,' '.join(words[h.argsort()[:-13:-1]])))
  (C,cc),(L,cl)=[score(A,H) for A in val]
  rows.append(dict(group=b,seed=seed,nC=sum(g.c=='C'),nL=sum(g.c=='L'),C=C,L=L,Macro=(C+L)/2,Gap=abs(C-L),CovC=cc,CovL=cl))
  print(time.ctime(),b,seed,C,L,cc,cl)
 sims=[]
 for a,h in itertools.combinations(hs,2):
  s=a@h.T
  sims.append(s[linear_sum_assignment(-s)].mean())
 for row in rows[-3:]:row['Stability']=np.mean(sims)
 r=pd.DataFrame(rows)
 r.to_csv('runs.csv',index=False)
 r.drop(columns='seed').groupby('group').mean().to_csv('summary.csv',float_format='%.7f')
 pd.DataFrame(tops,columns=['group','seed','topic','words']).to_csv('topics.csv',index=False)
 pd.concat(counts).to_csv('counts.csv',index=False)
