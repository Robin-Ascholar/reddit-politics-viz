from run import *
v,m,_=joblib.load('K40.joblib')
a,b,_=joblib.load('sample.joblib')
d=pd.read_csv('split.csv').query("set!='test'")
t=pd.read_csv('主题初审40.csv').set_index('topic')
ids=[0,2,24,30,10,34,11,13,15,18,38,21,20,31,22,35,36,9,12,4,7,33]
r=t.loc[ids,['初拟名称','count']].copy()
w=m.transform(v.transform(a+b))*np.linalg.norm(m.components_,axis=1)
w/=np.maximum(w.sum(1,keepdims=True),1e-12)
assert (w.sum(1)>.99).all()
x=pd.DataFrame(w[:,ids])*100
x.columns=ids
print(len(x),x.sum(axis=1).mean())
r['原始占比%']=x.mean()
for col,mask in [('22项占比%',d.year>0),('L%',d.community=='Liberal'),('C%',d.community=='Conservative'),('验证%',d.set=='valid')]:
 z=x[mask].sum();r[col]=100*z/z.sum()
y=x.groupby(d.year).sum()
y=y.div(y.sum(axis=1),axis=0)*100
r['峰年']=y.idxmax();r['峰值%']=y.max()
r=r.sort_values('22项占比%')
r.round(4).to_csv('22个主题权重.csv',encoding='utf-8-sig')
print(r.iloc[:,1:].round(2).to_string(header=False))
