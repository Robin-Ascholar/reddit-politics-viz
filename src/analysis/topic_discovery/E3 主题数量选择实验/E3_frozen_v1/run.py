import os,sys,time,itertools,joblib,psutil
os.environ['OPENBLAS_NUM_THREADS']=os.environ['OMP_NUM_THREADS']=os.environ['MKL_NUM_THREADS']='1'
import numpy as np,pandas as pd,sklearn
from sklearn.feature_extraction.text import TfidfVectorizer,ENGLISH_STOP_WORDS
from sklearn.decomposition import NMF
from pathlib import Path
news=set('said says say told according reported read click subscribe subscription newsletter advertisement copyright reserved share follow email posted published updated photo images getty article view comments continue reading print com www https http amp twitter facebook'.split())
media=set('reuters cnn fox msnbc nbc abc cbs breitbart huffpost politico ap afp nyt nytimes washingtonpost dailycaller newsmax newsweek huffington guardian associated press news'.split())
from scipy.optimize import linear_sum_assignment
from sklearn.preprocessing import normalize
from itertools import combinations
seeds=[(42,42),(42,43),(43,42),(43,43),(44,44)]
def evaluate(k):
 rows=[]; models=[]; hs=[]
 for a,b in seeds:
  idx=train.groupby(['year','community']).sample(frac=.9,random_state=a).index
  m=NMF(n_components=k,init='random',random_state=b,tol=.0005,max_iter=500).fit(X[idx])
  H=m.components_
  h=normalize(H)
  assert h.sum(1).min()>0
  hs.append(h);models.append(m)
  w=m.transform(V)
  def err(mask):
   u=w[mask];x=V[mask];d=x.multiply(x).sum()
   return np.sqrt(1+(((u@(H@H.T))*u).sum()-2*((x@H.T)*u).sum())/d)
  top=H.argsort()[:,-10:]
  scores=[]
  for t in top:
   z=B[:,t];co=(z.T@z).toarray()/B.shape[0]
   i,j=np.triu_indices(10,1);p=co[i,j];q=co.diagonal()
   ok=p>0
   s=np.full(45,-1.)
   s[ok]=np.log(p[ok]/(q[i]*q[j])[ok])/-np.log(p[ok])
   scores.append(s.mean())
  rows.append(dict(K=k,sample=a,init=b,iterations=m.n_iter_,NPMI=np.mean(scores),Diversity=len(np.unique(top))/top.size,Error=err(slice(None)),Liberal=err(lib),Conservative=err(~lib),Redundancy=(h@h.T-np.eye(k)).max(1).mean()))
 pairs=[];sim=np.eye(5)
 for i,j in combinations(range(5),2):
  c=hs[i]@hs[j].T
  score=c[linear_sum_assignment(-c)].mean()
  sim[i,j]=sim[j,i]=score
  pairs.append(dict(K=k,i=i,j=j,Stability=score,change='init' if seeds[i][0]==seeds[j][0] else 'sample' if seeds[i][1]==seeds[j][1] else 'both'))
 r=sim.sum(1).argmax()
 joblib.dump((v,models[r],seeds[r]),f'K{k}.joblib',compress=1)
 rows[r]['representative']=1
 print(k,r,flush=True)
 return rows,pairs
if __name__=='__main__':
 docs,val,_=joblib.load('sample.joblib')
 meta=pd.read_csv('split.csv',encoding='utf8')
 train=meta[meta.set=='train']
 lib=(meta[meta.set=='valid'].community=='Liberal').to_numpy()
 v=TfidfVectorizer(min_df=10,max_df=.85,max_features=50000,sublinear_tf=True,stop_words=sorted(set(ENGLISH_STOP_WORDS)|news|media),token_pattern=r'(?u)\b[a-zA-Z]{3,}\b')
 X=v.fit_transform(docs);V=v.transform(val);B=(X>0).astype(float).tocsc()
 print(X.shape,V.shape)
 results=joblib.Parallel(n_jobs=3)(joblib.delayed(evaluate)(k) for k in [40,30,25,20,15,12,10,8,6])
 d,p=[pd.DataFrame(sum(part,[])).sort_values('K') for part in zip(*results)]
 d.to_csv('runs.csv',index=False);p.to_csv('pairs.csv',index=False)
 s=d.groupby('K').mean()[['NPMI','Diversity','Error','Redundancy','Liberal','Conservative']]
 s['Stability']=p.groupby('K').Stability.mean()
 for c in ['sample','init']:s[c]=p[p.change==c].groupby('K').Stability.mean()
 s.to_csv('summary.csv');print(s.round(4).to_string())
