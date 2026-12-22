import joblib,collections
from pathlib import Path
sets=joblib.load('sample.joblib')
def grams(w):
 return zip(*(w[i:] for i in range(8)))
counts=collections.Counter()
for s in sets[0]:counts.update(set(grams(s.lower().split())))
bad={g for g,n in counts.items() if n>=4}
joblib.dump(bad,'clean/templates.joblib')
def strip(s):
 w=s.split()
 end=0
 for i,g in enumerate(grams(s.lower().split())):
  if g in bad:
   for j in range(max(i,end),i+8):w[j]=''
   end=i+8
 return ' '.join(' '.join(w).split())
out=[[strip(s) for s in b] for b in sets]
for b in out: print(len(b),sum(not s for s in b))
joblib.dump(out,'clean/sample.joblib',compress=1)
