from pathlib import Path
import pandas as pd,numpy as np
C=Path(__file__).resolve().parent
A,B,D=[next(C.parents[1].glob(f'E{i} *'))/'frozen_v1' for i in [4,5,7]]
read=lambda path:pd.read_csv(path)
s=read(C/'关注份额.csv')
assert np.allclose(s[['C','L','C_equal','L_equal']].sum(),1)
q=read(C/'季度.csv')
q=q[q[['nC','nL']].min(axis=1)>=30]
print(q.groupby(q.q.str[:4])[['JSD','equal_mean','HC','HL']].mean().round(3))
e=read(C/'事件.csv')
out=[]
for (event,days),a in e.groupby(['event','days']):
 before,after=a.iloc[:2].to_dict('records')
 r=a[(a.period>0)&(abs(a.JSD-before['JSD'])<=.01)&(a[['nC','nL']].min(axis=1)>=30)]
 out.append([event,days,before['nC'],before['nL'],after['nC'],after['nL'],before['JSD'],after['JSD'],after['JSD']-before['JSD'],None if r.empty or min(before['nC'],before['nL'])<30 else r.period.min()*days])
o=pd.DataFrame(out,columns='event days C0 L0 C1 L1 before after change return_start_day'.split())
o.to_csv(C/'事件摘要.csv',index=False,encoding='utf-8-sig')
print(o.round(4).to_string(index=False))
print(s.round(4).to_string(index=False,columns=['topic','C','L','gap','gap_equal','gap_lo','gap_hi']))
print(read(B/'R12.csv').groupby('K').cosine.agg(['mean','median','min']))
print(read(B/'R4.csv').pivot(index='topic',columns='mode',values='gap').round(4).to_string())
a=read(A/'阈值比较.csv')
assert len(a)==54
print(a[a.method=='M6_0.15_0.4_3'],a.iloc[6:].correlation.describe())
t=read(D/'稳定候选.csv')
assert len(t)+len(read(D/'低支持.csv'))==78
print(len(t),(t.FDR<.05).sum())
t.A=t.A.str[:3];t.B=t.B.str[:3]
print(t.head(6).round(4).to_string(index=False))
print(read(B/'来源.csv').nlargest(1,'C'),read(B/'来源.csv').nlargest(1,'L'))


