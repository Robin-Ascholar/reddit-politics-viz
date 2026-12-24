import os,sys,hashlib,joblib
from pathlib import Path
for key in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:os.environ[key]='1'
import pandas as pd,numpy as np
from sklearn.decomposition import NMF
from sklearn.preprocessing import normalize
from scipy.spatial.distance import jensenshannon
from scipy.stats import entropy,norm,false_discovery_control
from scipy.optimize import linear_sum_assignment
root=Path(__file__).resolve().parents[2]
A,B,C,D=[next(root.glob(f'E{i} *'))/'frozen_v1' for i in range(4,8)]
for p in (A,B,C,D):p.mkdir(exist_ok=True)
F=next(root.glob('E3 */E3_frozen_v1'))
for line in (F/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
 digest,file=line.split('  ')
 with open(F/file,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==digest
print('SHA ok')
sys.path.insert(0,str(root.parents[1]/'reddit-politics-viz/scripts'))
from inspect_course import iter_records,SOURCE
def save(folder,name,t):t.to_csv(folder/(name+'.csv'),encoding='utf-8-sig',index=False,float_format='%.9g')
v,m,seeds=joblib.load(F/'K40.joblib')
meta=pd.read_csv(F/'split.csv')
docs,val,test=joblib.load(F/'sample.joblib')
assert [hashlib.sha256(x.lower().encode()).hexdigest() for x in docs+val+test]==meta.sha256.tolist()
mapping=pd.read_csv(F/'13个展示主题.csv')
names=(mapping.二级编号+' '+mapping.完整名称).tolist()
K=13
R=np.zeros((40,K))
for j,s in enumerate(mapping.原编号):R[list(map(int,s.split('+'))),j]=1
assert R.sum()==22 and R.sum(1).max()==1
G=pd.get_dummies(mapping.一级类别,dtype=float)
def project(ss):
 w=m.transform(v.transform(ss))
 return normalize(w*np.linalg.norm(m.components_,axis=1),norm='l1')
if __name__=='__main__':
 print(seeds,len(docs),len(val),len(test))
 from itertools import islice
 def records():
  for g in ['Conservative','Liberal']:
   for i,r in enumerate(iter_records(SOURCE/'all_articles'/(g+'.json'))):
    s=' '.join(r['articles'].split())
    n=s.count(' ')+1
    if 100<=n<=5000:yield (g[0],i,int(r['created_utc']),r['url_domain'].strip().lower(),r['urls'],n,hashlib.sha256(s.lower().encode()).hexdigest()),s
 stream=records()
 rows=[];seen={};parts=[]
 while batch:=list(islice(stream,4000)):
  ss=[]
  for row,s in batch:
   if row[-1] not in seen:seen[row[-1]]=len(seen);ss.append(s)
   rows.append((*row,seen[row[-1]]))
  if ss:parts.append(project(ss));np.save(A/f"chunk{len(rows)}.npy",parts[-1])
  print(len(rows),len(seen))
 d=pd.DataFrame(rows,columns='g idx time source url words hash id'.split())
 d['date']=pd.to_datetime(d.time,unit='s').dt.normalize()
 d['q']=d.date.dt.to_period('Q')
 d['split']=d.hash.map(meta.set_index('sha256')['set']).fillna('outside')
 assert d.hash.isin(meta.sha256).groupby(d.hash).max().sum()==4400
 joblib.dump((d,np.vstack(parts)),A/'full.pkl')

