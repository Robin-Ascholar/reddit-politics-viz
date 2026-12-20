from pathlib import Path
import sys,io,zipfile,hashlib,time,datetime
import pandas as pd,numpy as np
from scipy.sparse import save_npz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
sys.path.insert(0,'../../../reddit-politics-viz/scripts')
from inspect_course import iter_records
seen=set()
rows=[]
with open('texts.tmp','w',encoding='utf8') as out:
 for c in ['Liberal','Conservative']:
  name=f'data/course/raw/reddit_ideology_v1/all_articles/{c}.json'
  for i,r in enumerate(iter_records(Path('../../../reddit-politics-viz')/name)):
   s=' '.join((r['articles'] or '').split())
   if not 100<=s.count(' ')+1<=5000:continue
   h=hashlib.sha256(s.lower().encode()).hexdigest()
   if h in seen:continue
   seen.add(h)
   t=datetime.datetime.fromtimestamp(float(r['created_utc']),datetime.timezone.utc)
   if 2011<=t.year<=2021:
    rows.append((c[0],i,h,t.year,t.year*10+(t.month-1)//3+1))
    print(s,file=out)
  print(c,len(rows))
d=pd.DataFrame(rows,columns=['c','index0','hash','year','quarter'])
tr,va=train_test_split(d.index,test_size=.2,random_state=42,stratify=d[['c','quarter']])
d['valid']=d.index.isin(va)
d.to_csv('split.csv',index=False)
print(d.groupby(['valid','c']).size())
v=TfidfVectorizer(stop_words='english',min_df=10,max_df=.85,max_features=50000,sublinear_tf=True,dtype=np.float32)
for flag in [False,True]:
 with open('texts.tmp',encoding='utf8') as f:
  docs=(s for s,b in zip(f,d.valid) if b==flag)
  X=(v.transform if flag else v.fit_transform)(docs)
 print(X.shape,X.nnz)
 save_npz('valid.npz' if flag else 'train.npz',X,compressed=False)
np.save('words',v.get_feature_names_out().astype(str))
Path('texts.tmp').unlink()

