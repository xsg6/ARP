from common import *
import tempfile
from types import SimpleNamespace
import numpy as np,pandas as pd,torch
from scorer import Scorer,train_head
torch.set_num_threads(2)
checks=[]
def check(name,ok):assert ok,name;checks.append(name)
x=np.random.default_rng(1).normal(size=(12,3)).astype(np.float32);h=np.random.default_rng(2).normal(size=(12,10,10)).astype(np.float32)
frame=pd.DataFrame(dict(correct=[0,1]*6,group=['a']*4+['b']*4+['c']*4))
train=np.arange(12)<8;val=~train
for mode,expected in [('diff',3),('edit_small',7),('edit_large',9),('large',6),('fusion',13),('mean',13),('last',13),('no_rank',13)]:
 net=Scorer(mode,3,[4,6],4,8,0.);check(mode+'-width',net.head[0].in_features==expected)
 with torch.inference_mode():p=net(torch.tensor(x),torch.tensor(h))
 check(mode+'-finite',p.shape==(12,) and torch.isfinite(p).all().item())
net=Scorer('mean',3,[4,6],4,8,0.);net.eval()
with torch.inference_mode():
 a=net(torch.tensor(x),torch.tensor(h));b=net(torch.tensor(x),torch.tensor(h[:,::-1,:].copy()))
check('mean-position-permutation-invariance',torch.allclose(a,b,atol=1e-6))
with tempfile.TemporaryDirectory(dir=ROOT) as d:
 args=SimpleNamespace(device='cpu',attention_width=4,hidden_width=8,dropout=0.,learning_rate=.001,weight_decay=.0001,batch_size=4,epochs=2,patience=1,rank_weight=.5,rank_margin=.2,checkpoint=str(Path(d)/'head.pt'),timing=str(Path(d)/'seconds.npy'))
 pred=train_head('edit_large',11,frame,x,h,train,val,[4,6],args)
 check('synthetic-training-finite',pred.shape==(12,) and np.isfinite(pred).all())
 check('measured-inference-times',np.isfinite(np.load(args.timing)).all())
split=read(ROOT/'split.json');check('defect-disjoint-split',not set(split['fit_defects'])&set(split['validation_defects']))
check('target-not-fit',not (set(split['fit_defects'])|set(split['validation_defects']))&set(split['target_defects']))
save(ROOT/'implementation-check.json',dict(passed=True,checks=checks,count=len(checks),scope='Synthetic architecture, training, timing and partition checks; no real experiment outcomes.'))
print(json.dumps(dict(passed=True,count=len(checks))))
