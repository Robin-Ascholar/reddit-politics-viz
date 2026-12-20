import os,sys,time,itertools,joblib,psutil
os.environ['OPENBLAS_NUM_THREADS']=os.environ['OMP_NUM_THREADS']=os.environ['MKL_NUM_THREADS']='1'
import numpy as np,pandas as pd,sklearn
from sklearn.feature_extraction.text import TfidfVectorizer,ENGLISH_STOP_WORDS
from sklearn.decomposition import NMF
from pathlib import Path
news=set('said says say told according reported read click subscribe subscription newsletter advertisement copyright reserved share follow email posted published updated photo images getty article view comments continue reading print com www https http amp twitter facebook'.split())
media=set('reuters cnn fox msnbc nbc abc cbs breitbart huffpost politico ap afp nyt nytimes washingtonpost dailycaller newsmax newsweek huffington guardian associated press news'.split())
people=set('trump donald obama barack clinton hillary biden joe sanders bernie bush romney mitt pelosi nancy cruz ted mccain putin vladimir'.split())
def run(name,g,d,s,test=False):
 train,val,hold=joblib.load('sample.joblib')
 t=time.perf_counter()
 if test:v,m=joblib.load(name+'.joblib');val=hold;name='test'
 else:
  stop=sorted(set(ENGLISH_STOP_WORDS).union(*[news,media,people][:s-1]))
  v=TfidfVectorizer(ngram_range=(1,g),min_df=d,max_df=.85,max_features=50000,sublinear_tf=True,norm='l2',stop_words=stop)
  X=v.fit_transform(train)
  m=NMF(n_components=20,init='nndsvda',random_state=42,max_iter=500,tol=.0005)
  m.fit(X)
 seconds=time.perf_counter()-t
 peak=psutil.Process().memory_info().peak_wset/2**20
 if not test:joblib.dump((v,m),name+'.joblib',compress=2)
 x=v.transform(val)
 W=m.transform(x)*np.linalg.norm(m.components_,axis=1)
 W/=np.maximum(W.sum(axis=1,keepdims=True),1e-30)
 np.save(name+'.npy',W)
 idx=np.argsort(-m.components_,axis=1)[:,:10]
 words=v.get_feature_names_out()[idx]
 B=(x[:,idx.flatten()].toarray()>0).reshape(len(val),20,10)
 i,j=np.triu_indices(10,1)
 pairs=(B[:,:,i]&B[:,:,j]).reshape(len(val),-1).astype(float)
 def score(weights):
  p=(weights@B.reshape(len(val),-1)).reshape(-1,20,10)
  q=(weights@pairs).reshape(-1,20,45)
  with np.errstate(all='ignore'):
   return np.where(q>0,np.log(q/(p[:,:,i]*p[:,:,j]))/-np.log(q),-1).mean(2)
 scores=score(np.ones((1,len(val)))/len(val))[0]
 boot=score(np.random.default_rng(42).multinomial(len(val),np.full(len(val),1/len(val)),500)/len(val)).mean(1)
 lo,hi=np.percentile(boot,[2.5,97.5])
 hits=[sum(bool(media.intersection(w.split())) for w in row) for row in words]
 pd.DataFrame(dict(topic=range(1,21),npmi=scores,media_hits=hits,terms=[' | '.join(r) for r in words])).to_csv(name+'_topics.csv',index=False)
 row=dict(group=name,ngram=g,min_df=d,stop=s,vocab=len(v.vocabulary_),npmi=scores.mean(),low=lo,high=hi,diversity=len(set(idx.flatten()))/200,coverage=(W.sum(1)>0).mean(),media=sum(h>=3 for h in hits),fit_s=seconds,peak_MiB=peak,iterations=m.n_iter_)
 df=pd.DataFrame([row])
 df.to_csv(name+'_metrics.csv',index=False)
 print(df.round(4).to_string(index=False,header=False))
if __name__=='__main__':
 import subprocess
 if len(sys.argv)>1:run(sys.argv[1],*map(int,sys.argv[2:]))
 else:
  def batch(configs):
   for a in configs:subprocess.run([sys.executable,__file__,*map(str,a)],check=True)
   return pd.concat([pd.read_csv(a[0]+'_metrics.csv') for a in configs],ignore_index=True)
  f=batch([(f'F{i}',g,d,1) for i,(g,d) in enumerate([(1,10),(1,20),(2,5),(2,10),(2,20),(2,50)],1)])
  best=f.loc[f.npmi.idxmax()]
  g,d=int(best.ngram),int(best.min_df)
  s=batch([(f'S{i}',g,d,i) for i in range(1,5)])
  pd.concat([f,s]).to_csv('results.csv',index=False)
