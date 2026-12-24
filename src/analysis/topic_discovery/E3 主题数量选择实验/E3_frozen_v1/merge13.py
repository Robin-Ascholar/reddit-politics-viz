from weights import x,d,r
import pandas as pd
groups={'国会与政治资金':[0,2],'选举与民调':[30,24],'特朗普与拜登':[7],'罗姆尼':[4],'克林顿与桑德斯':[33],'俄罗斯干预选举调查':[12],'司法与法律':[21],'公共安全':[20,31],'外交与移民':[36,35],'税收与就业':[10,34],'社会与教育':[15,11],'社会价值观':[18,38],'医疗与公共卫生':[13,9]}
groups['经济与环境政策']=groups.pop('税收与就业')+[22]
assert sorted(sum(groups.values(),[]))==sorted(x.columns)
z=pd.DataFrame({k:x[v].sum(axis=1) for k,v in groups.items()})
out=pd.DataFrame(index=z.columns)
for name,mask in [('总体%',d.year>0),('Liberal%',d.community=='Liberal'),('Conservative%',d.community=='Conservative')]:
 a=z[mask].sum()
 out[name]=a/a.sum()*100
out['原编号']=['+'.join(map(str,v)) for v in groups.values()]
out['原主题']=['、'.join(r.loc[v,'初拟名称']) for v in groups.values()]
out=out.sort_values('总体%',ascending=False)
out.index.name='展示主题'
parents={'01 政治与制度':['T03','T06','T11'],'02 经济与民生':['T01','T08'],'03 社会与文化':['T02','T05','T09'],'04 国际事务':['T04','T10'],'05 政治人物':['T07','T12','T13']}
codes=dict(zip('经济与环境政策 社会与教育 国会与政治资金 外交与移民 公共安全 选举与民调 特朗普与拜登 医疗与公共卫生 社会价值观 俄罗斯干预选举调查 司法与法律 克林顿与桑德斯 罗姆尼'.split(),[f'T{i:02}' for i in range(1,14)]))
lookup={code:key for key,items in parents.items() for code in items}
out['二级编号']=out.index.map(codes)
out['一级类别']=out['二级编号'].map(lookup)
out.groupby('一级类别')[['总体%','Liberal%','Conservative%']].sum().round(4).to_csv('5个一级类别.csv',encoding='utf-8-sig')
notes={'经济与环境政策': '税收、就业与工资、气候与能源', '社会与教育': '种族议题、社会历史、学校与校园', '国会与政治资金': '国会议程、政治捐款', '外交与移民': '战争与外交、移民与边境管理', '公共安全': '警察执法、枪支政策与枪击事件', '选举与民调': '选民投票、民意调查', '医疗与公共卫生': '医疗保险、新冠疫情', '社会价值观': '婚姻、宗教与堕胎政策', '司法与法律': '最高法院、法官与司法裁决'}
out['完整名称']=[n+'（'+notes[n]+'）' if n in notes else n for n in out.index]
out.round(4).to_csv('13个展示主题.csv',encoding='utf-8-sig')
print(out.iloc[:,:3].round(2).to_string())
