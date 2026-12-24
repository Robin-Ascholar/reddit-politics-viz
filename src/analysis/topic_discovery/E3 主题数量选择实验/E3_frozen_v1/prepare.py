import sys,random,hashlib,datetime,collections,joblib,csv
from pathlib import Path
root=Path('../../../reddit-politics-viz')
sys.path.insert(0,str(root/'scripts'))
from inspect_course import iter_records
def records(c):
 return iter_records(root/f'data/course/raw/reddit_ideology_v1/all_articles/{c}.json')
rng=random.Random(42)
seen=set()
groups=collections.defaultdict(list)
counts=collections.Counter()
for c in ['Liberal','Conservative']:
 for i,r in enumerate(records(c)):
  s=' '.join((r['articles'] or '').split())
  if not 100<=s.count(' ')+1<=5000:continue
  h=hashlib.sha256(s.lower().encode()).hexdigest()
  if h in seen:continue
  seen.add(h)
  y=datetime.datetime.fromtimestamp(float(r['created_utc']),datetime.timezone.utc).year
  k=c,y
  counts[k]+=1
  a=groups[k]
  j=rng.randrange(counts[k])
  row=(c,y,i,h,r["url_domain"],r["urls"],s)
  if len(a)<200:a.append(row)
  elif j<200:a[j]=row
 print(c,i+1,len(seen),flush=True)
sets=[[],[],[]]
for y in sorted(set(y for c,y in groups)):
 n=min(len(groups[c,y]) for c in ['Liberal','Conservative'])//20*20
 print(y,n)
 for c in ['Liberal','Conservative']:
  a=groups[c,y]
  rng.shuffle(a)
  for b,l,u in zip(sets,[0,14,17],[14,17,20]):b.extend(a[n*l//20:n*u//20])
with open('split.csv','w',newline='',encoding='utf8') as f:
 w=csv.writer(f)
 w.writerow(['set','community','year','index0','sha256','domain','url'])
 for name,b in zip(['train','valid','test'],sets):
  rng.shuffle(b)
  for r in b:w.writerow([name,*r[:6]])
print(list(map(len,sets)))
joblib.dump([[r[-1] for r in b] for b in sets],'sample.joblib',compress=1)



