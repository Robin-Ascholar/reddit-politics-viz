import sys,pathlib
sys.path.insert(0,str(next(pathlib.Path(__file__).resolve().parents[2].glob('E4 */frozen_v1'))))
from base import *
X=v.transform(docs)
idx=meta[meta.set=='train'].groupby(['year','community']).sample(frac=.9,random_state=seeds[0]).index
H=normalize(m.components_)
def run(k,b):
 alt=NMF(k,init='random',random_state=b,tol=.0005,max_iter=500).fit(X[idx])
 sim=H@normalize(alt.components_).T
 ii,jj=linear_sum_assignment(-sim)
 joblib.dump(alt,B/f'{k}_{b}.joblib',compress=1)
 matched=dict(zip(ii,jj))
 return [[k,b,alt.n_iter_,i,names[R[i].argmax()],matched.get(i),sim[i,matched[i]] if i in matched else 0,sim[i].max()] for i in np.where(R.sum(1))[0]]
if __name__=='__main__':
 rows=joblib.Parallel(n_jobs=3,verbose=5)(joblib.delayed(run)(k,b) for k in (35,40,45) for b in range(44,49))
 save(B,'R12',pd.DataFrame(sum(rows,[]),columns='K seed iterations original topic match cosine nearest'.split()))

