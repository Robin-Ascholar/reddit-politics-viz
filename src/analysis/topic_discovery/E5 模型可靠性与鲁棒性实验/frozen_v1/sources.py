sources=[d.source.iloc[i].value_counts() for i in groups]
common=sources[0].index.intersection(sources[1].index)
rows=[]
for mode in ['all','remove_top','common','equal_common','unique']:
 shares=[]
 for idx,s in zip(groups,sources):
  a=d.iloc[idx]
  if mode=='remove_top':a=a[a.source!=s.index[0]]
  if mode.startswith(('common','equal')):a=a[a.source.isin(common)]
  if mode=='unique':a=a.drop_duplicates('id')
  shares.append(np.average(P[a.index],axis=0,weights=1/a.source.map(s) if mode=='equal_common' else None))
 shares=[x/x.sum() for x in shares]
 rows.extend([mode,t,x,y,x-y] for t,x,y in zip(names,*shares))
save(B,'R4',pd.DataFrame(rows,columns='mode topic C L gap'.split()))
save(B,'来源',pd.concat(sources,axis=1,keys=['C','L']).rename_axis('source').reset_index())
print('E5 done')


