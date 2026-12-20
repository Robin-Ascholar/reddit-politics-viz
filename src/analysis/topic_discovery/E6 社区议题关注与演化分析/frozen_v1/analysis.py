from scipy.sparse import csr_matrix,hstack
rng=np.random.default_rng(2026)
ii,jj=np.triu_indices(K)
M=[]
for ix in groups:
 x=csr_matrix((np.ones(len(ix)),(d.id.iloc[ix],np.arange(len(ix)))),shape=(len(W),len(ix)))
 l=L[ix]
 M.append(hstack([csr_matrix(x.sum(1)),x@csr_matrix(P[ix]),x@csr_matrix(l[:,ii]&l[:,jj])]).tocsr())
M=hstack(M).T.tocsr()
samples=[]
for _ in range(50):
 weights=np.array([np.bincount(rng.integers(len(W),size=len(W)),minlength=len(W)) for j in range(10)])
 samples.append((M@weights.T).T)
boot=np.vstack(samples).reshape(-1,2,1+K+len(ii))
bootN=boot[:,:,0]
boot=boot[:,:,1:]
total=boot[:,:,:K].sum(2)
bp=boot[:,:,:K]/total[:,:,None]
def interval(x):return np.nanpercentile(x,[2.5,97.5],axis=0)
def share(a):
 z=P[a].sum(0);return z/z.sum()
def js(a,b):return jensenshannon(a,b,base=2)**2
def measure(a,b):
 p,r=share(a),share(b)
 return [len(a),len(b),js(p,r),entropy(p,base=K),entropy(r,base=K),*p,*r]
cols='nC nL JSD HC HL'.split()+[g+str(i+1) for g in 'CL' for i in range(K)]
rows=[];equal=[]
for q,f in d.groupby('q'):
 a,b=[f.index[f.g==g].to_numpy() for g in 'CL']
 n=min(len(a),len(b))
 if n==0:continue
 v=measure(a,b)
 sims=[js(*[share(rng.choice(i,n,replace=False)) for i in [a,b]]) for j in range(100)]
 rows.append([q,*v,np.mean(sims),*interval(sims)])
 if n>=30:equal.append(v[5:])
save(C,'季度',pd.DataFrame(rows,columns=['q',*cols,'equal_mean','equal_low','equal_high']))
p,r=[share(i) for i in groups]
u,w=np.mean(equal,0).reshape(2,K)
summary=pd.DataFrame(dict(topic=names,C=p,L=r,gap=p-r,C_equal=u,L_equal=w,gap_equal=u-w,rateC=L[groups[0]].mean(0),rateL=L[groups[1]].mean(0)))
for key,z in zip(['C','L','gap'],[bp[:,0],bp[:,1],bp[:,0]-bp[:,1]]):
 summary[key+'_lo'],summary[key+'_hi']=interval(z)
summary['rankC']=summary.C.rank(ascending=False)
summary['rankL']=summary.L.rank(ascending=False)
save(C,'关注份额',summary)
level=pd.DataFrame(dict(category=G.columns,C=p@G.values,L=r@G.values,gap=(p-r)@G.values,C_equal=u@G.values,L_equal=w@G.values))
level['lo'],level['hi']=interval((bp[:,0]-bp[:,1])@G.values)
save(C,'一级类别',level)
save(C,'一级季度',pd.DataFrame([[a[0],*list(np.array(a[6:6+K])@G.values),*list(np.array(a[6+K:6+2*K])@G.values)] for a in rows],columns=['q']+[g+x for g in 'CL' for x in G.columns]))
rows=[]
for event in ['2016-11-08','2020-11-03','2020-05-25']:
 days=(d.date-pd.Timestamp(event)).dt.days.to_numpy()
 def window(start,width):
  a,b=[i[(days[i]>=start)&(days[i]<start+width)] for i in groups]
  return measure(a,b) if min(len(a),len(b)) else [len(a),len(b)]+[np.nan]*(len(cols)-2)
 for width in [7,14,28,56]:
  before=window(-width,width)
  for j in range(-1,113//width):
   rows.append([event,width,j,*window(j*width,width),before[2]])
save(C,'事件',pd.DataFrame(rows,columns=['event','days','period',*cols,'baseline']))
print('E6 done')


