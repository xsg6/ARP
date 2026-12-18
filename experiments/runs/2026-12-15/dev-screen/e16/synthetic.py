"""Synthetic boundary/rotation checks. No study data."""
import prefix as f,report as r,verify as v
from collections import Counter
arms={'a':[0,1,2],'b':[0],'c':[],'d':[1,0],'e':[0,1]}
sizes={b:len(a) for b,a in arms.items()}
db={b:{'n':len(x),'win':dict(ids=x,prep=8)} for b,x in arms.items()}
fees={k:2 for k in ['initR','initS','initF','pop','putR','putS','putF','same','switch']}
fees['switch']=6
ev={b:[(10+j,b=='e' or j==1,3 if j<len(a)-1 else 0) for j,i in enumerate(a) if j<=1 and (b!='e' or j==0)] for b,a in arms.items()}
seq={}
for b,t in ev.items():
 seq[b]=v.Slots((arms[b][j],*x) for j,x in enumerate(t));seq[b].prep=8
n=0
for order in f.rotate(list(arms)):
 for m in 'RFS':
  for cap in range(3,161):
   a=f.simulate(m+'.win',order,sizes,db,ev,fees,cap)
   b=v.times(order,m,db,seq,fees,cap)
   assert a==b,(m,cap,a,b)
   n+=1
print('synthetic parity all cases',n)
from fractions import Fraction as Q
x={'a':[0,3,15]};y={'a':[0,2,11]}
test={'a':[[1,'passed',None],[2,'passed',None]]}
assert r.diff(x,y,4,test,180)[2:4]==(0,Q(1,4))
assert r.diff(x,{'a':[1,2,11]},4,test,180)[2:4]==(Q(-1,2),Q(3,4))
print('OK one latent value per identity across all starts')
