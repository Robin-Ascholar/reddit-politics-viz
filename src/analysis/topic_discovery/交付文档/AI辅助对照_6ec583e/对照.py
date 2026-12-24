from pathlib import Path
o=Path(__file__).resolve().parent
d=next(o.parents[1].glob('E4 */frozen_v1'))
s=(d/'score.py').read_text(encoding='utf-8-sig').replace('A/f','o/f').replace('双人','同AI').replace("save(A,'人工评价'","save(o,'AI辅助对照'").replace('from base import *',"""A=d
K=13
names=pd.read_csv(A/'权重.csv',nrows=0).columns[:13].tolist()
def save(folder,name,t):t.to_csv(folder/(name+'.csv'),index=False,encoding='utf-8-sig')""").replace("src.index('def counts')","src.index('groups=',src.index('rank='))").replace('name!=best',"name not in [best,'M6_0.15_0.4_3']")
__file__=str(d/"score.py")
exec(s)
print(best,pd.DataFrame(rows).tail(8).round(3))
