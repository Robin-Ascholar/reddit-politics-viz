cases=[];pairs=[]
for h,(i,j) in enumerate(zip(ii,jj)):
 if i==j:continue
 row=[names[i],names[j]]
 for g,ix,c,f in zip('CL',groups,base,lift):
  row.extend([c[i,j],c[i,j]/c[i,i],c[i,j]/c[j,j],f[i,j]])
  a=ix[L[ix,i]&L[ix,j]]
  for x in a[np.argsort(-(P[a,i]*P[a,j]))[:3]]:
   cases.append([i+1,j+1,g,*d.loc[x,['date','source','url','id','idx']]])
 if ok[i,j]:
  z=boot[:,:,K:]
  with np.errstate(all='ignore'):
   b=np.log2(z[:,:,h]*bootN/z[:,:,np.where((ii==i)&(jj==i))[0][0]]/z[:,:,np.where((ii==j)&(jj==j))[0][0]])
   y=b[:,0]-b[:,1]
  y=y[np.isfinite(y)]
  row.extend([delta[i,j],*interval(y),2*norm.sf(abs(delta[i,j])/y.std(ddof=1))])
 else:row.extend([np.nan]*4)
 pairs.append(row)
tab=pd.DataFrame(pairs,columns='A B nC B_given_A_C A_given_B_C liftC nL B_given_A_L A_given_B_L liftL D low high p'.split())
valid=tab.p.notna()
if valid.any():tab.loc[valid,'FDR']=false_discovery_control(tab.loc[valid,'p'])
save(D,'稳定候选',tab[valid].sort_values('p'))
save(D,'低支持',tab[~valid])
save(D,'代表报道',pd.DataFrame(cases,columns='A B g date source url id idx'.split()))
print('E7 done')


