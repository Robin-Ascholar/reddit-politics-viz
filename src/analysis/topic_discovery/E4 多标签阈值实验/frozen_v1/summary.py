from base import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams['font.family']='Microsoft YaHei'
def read(p,n):return pd.read_csv(p/(n+'.csv'))
a=read(A,'分集比较')
h=read(B,'R12')
z=read(B,'R4')
f,ax=plt.subplots(1,2,figsize=(12,5),layout='constrained')
for subset,group in a.groupby('split'):
 x=group.iloc[6:]
 ax[0].scatter(x.cardinality,x.coverage,label=subset,alpha=.65)
ax[0].legend()
ax[0].set(xlabel='每条平均标签数',ylabel='至少一个标签的比例',title='48 组动态阈值')
y=a[a.method=='M6_0.15_0.4_3']
y.set_index('split')[['coverage','multi']].rename(columns={'coverage':'覆盖率','multi':'多标签率'}).plot.bar(ax=ax[1],rot=0,title='默认阈值')
f.savefig(A/'阈值.png',dpi=150)
f,ax=plt.subplots(1,2,figsize=(13,6),layout='constrained')
h.groupby(['topic','K']).cosine.mean().unstack().rename(index=lambda s:s.split('（')[0]).plot.barh(ax=ax[0],title='保留分量的平均匹配余弦')
z.pivot(index='topic',columns='mode',values='gap').rename(index=lambda s:s[:3]).plot.barh(ax=ax[1],title='各来源口径的 C−L 份额差')
f.savefig(B/'鲁棒性.png',dpi=150)
s=read(C,'关注份额')
p=read(D,'稳定候选')
q=read(C,'季度')
q=q[q[['nC','nL']].min(axis=1)>=30]
q=q.groupby(q.q.str[:4])[['JSD','equal_mean','HC','HL']].mean().reset_index()
r=read(B,'R3').iloc[6:]
def table(t):return '\n\n'+t.to_markdown(index=False,floatfmt='.5g')+'\n\n'
report=(A/'方法.md').read_text(encoding='utf-8-sig')
for folder,title,items in [(A,'E4 多标签阈值',[read(A,'留出集检查'),a[(~a.method.str.startswith('M6'))|(a.method=='M6_0.15_0.4_3')]]),(B,'E5 鲁棒性',[h.groupby('K').agg(mean=('cosine','mean'),nearest=('nearest','mean'),max_iterations=('iterations','max')).reset_index(),r[['supported','shared','correlation']].describe().reset_index(),z.pivot(index='topic',columns='mode',values='gap').reset_index()]),(C,'E6 关注与演化',[read(C,'一级类别'),s[['topic','C','L','gap','gap_lo','gap_hi','gap_equal']],q,read(C,'事件摘要')]),(D,'E7 关联结构',[p[['A','B','nC','nL','B_given_A_C','B_given_A_L','liftC','liftL','D','low','high','FDR']]])]:
 section='## '+title+'\n'+''.join(map(table,items))
 report+=section
 (folder/'结果.md').write_text(section,encoding='utf8')
out=root/'交付文档'
out.mkdir(exist_ok=True)
(out/'E4-E7 冻结版v1.md').write_text(report,encoding='utf8')
print(h.groupby('K').cosine.mean(),r.correlation.describe(),len(p),(p.FDR<.05).sum())
