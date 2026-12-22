from pathlib import Path
import pandas as pd,numpy as np,hashlib,sys,re,sqlite3
import os
D=Path(os.environ['A1_DIR'])
repo=Path(__file__).resolve().parents[3]
sys.path[:0]=['.deps',str(repo/'scripts')]
def save(x,n):x.to_csv(n+'.csv',index=False,encoding='utf-8-sig')
def sha(s):return hashlib.sha256(s.lower().encode()).hexdigest()
def index():
 r=pd.read_csv(D/'记录索引.csv',keep_default_na=False)
 r['docId']=r.g+':'+r.idx.astype(str)
 assert len(r)==r.docId.nunique()==220832 and r.hash.nunique()==r.id.nunique()==len(r.drop_duplicates(['id','hash']))==219851
 return r
if __name__=='__main__':
 from inspect_course import iter_records,SOURCE
 r=index()
 from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
 lex=SentimentIntensityAnalyzer().lexicon
 db=sqlite3.connect('cache.db')
 db.execute('create table if not exists scores(h text primary key,v real)')
 scores=dict(db.execute('select * from scores'))
 seen=set()
 rows=iter(r.itertuples())
 for g in ['Conservative','Liberal']:
  for i,x in enumerate(iter_records(SOURCE/'all_articles'/(g+'.json'))):
   s=' '.join(x['articles'].split())
   if not 100<=s.count(' ')+1<=5000:continue
   z=next(rows)
   assert (g[0],i,sha(s),int(x['created_utc']))==(z.g,z.idx,z.hash,z.time)
   if z.split=='test' or z.hash in scores:continue
   vals=[lex[w] for w in re.findall("[a-z']+",s.lower()) if w in lex]
   v=sum(vals)/max(1,len(vals))
   scores[z.hash]=v
   db.execute('insert into scores values(?,?)',(z.hash,v))
   if len(scores)%5000==0:db.commit();print(len(scores),flush=True)
 db.commit()
 assert next(rows,None)==None
 r['score']=r.hash.map(scores)
 assert r.score.isna().equals(r.split.eq('test'))
 r['sentiment']=np.select([r.score<-.25,r.score>.25],['negative','positive'],'neutral')
 r.loc[r.score.isna(),'sentiment']=None
 r['reason']=np.where(r.score.isna(),'test_isolated','')
 r['model']='VADER-lexicon-3.3.2'
 r['input']='word_mean_0.25'
 for c in ['negative','neutral','positive']:r['p_'+c]=np.nan
 save(r.drop(columns=['url']),'正式V4')
 print('S0 OK',r.sentiment.value_counts())
