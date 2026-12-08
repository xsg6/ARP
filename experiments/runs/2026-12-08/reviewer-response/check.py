from common import *
import tempfile,signal
import numpy as np,torch
from model import Network
from metrics import evaluate,retention
from compass_model import contrastive
from torch import nn
torch.set_num_threads(2);checks=[]
def check(name,value):
    assert value,name
    checks.append(name)
for length in range(1,501):
    ten=np.maximum(1,np.arange(1,11)*length//10)-1
    for k in [1,2,5,10]:
        exact=np.maximum(1,np.arange(1,k+1)*length//k)-1
        assert np.array_equal(ten[positions(k)],exact)
check('exact-nested-position-sampling-2000-cases',True)
x=torch.randn(8,6);h=torch.randn(8,10,10)
for source in ['edit_large','fusion']:
    for pooling in ['mean','attention']:
        for k in [1,2,5,10]:
            net=Network(source,pooling,k,xdim=6,widths=[4,6],hidden=8,attention=4,dropout=0)
            y=net(x,h);check(f'network-{source}-{pooling}-{k}',y.shape==(8,) and torch.isfinite(y).all().item())
net=Network('fusion','mean',10,xdim=6,widths=[4,6],hidden=8,dropout=0).eval()
check('mean-permutation-invariant',torch.allclose(net(x,h),net(x,h.flip(1)),atol=1e-6))
a=Network('fusion','mean',1,xdim=6,widths=[4,6],hidden=8,dropout=0).eval()
b=Network('fusion','attention',1,xdim=6,widths=[4,6],hidden=8,dropout=0).eval();b.head.load_state_dict(a.head.state_dict())
check('single-position-attention-equals-mean',torch.allclose(a(x,h),b(x,h),atol=1e-6))
fake=[dict(id=str(i),defect='v' if i<3 else 't',project='p',correct=[0,None,1,1,0,None][i],status=['compile_failed','passed','passed','passed','tests_failed','passed'][i],gen_score=-i) for i in range(6)]
scores=np.array([3,2,1,1,3,2.]);split=dict(validation_defects=['v'],target_defects=['t'])
metrics,records=evaluate(fake,scores,['t'])
check('unknown-kept-in-ranking',records[0]['first_rank']==3 and records[0]['unknown']==1)
policy=retention(fake,scores,split)
check('retention-calibration-uses-validation',all(p['k']==3 for p in policy))
fake2=[dict(r) for r in fake];fake2[3]['correct']=0
check('target-label-change-does-not-change-k',[p['k'] for p in retention(fake2,scores,split)]==[p['k'] for p in policy])
class Tiny(nn.Module):
    def __init__(self):
        super().__init__();self.emb=nn.Embedding(30,5)
    def forward(self,input_ids,attention_mask):
        from types import SimpleNamespace
        return SimpleNamespace(pooler_output=self.emb(input_ids).mean(1))
tiny=Tiny();aa=torch.randint(1,30,(8,9));loss=contrastive(tiny,aa,aa)
loss.backward();check('contrastive-loss-finite-backprop',torch.isfinite(loss).item() and tiny.emb.weight.grad is not None)
with tempfile.TemporaryDirectory(dir=ROOT) as d:
    p=Path(d)/'scalar.json';save(p,dict(i=np.int64(2),b=np.bool_(True)))
    check('numpy-json-roundtrip',read(p)==dict(i=2,b=True))
start=time.monotonic()
p=subprocess.Popen([PY,'-c','import time; time.sleep(30)'],start_new_session=True)
try:p.wait(timeout=.2)
except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
check('independent-deadline-process-group',time.monotonic()-start<2 and p.returncode!=0)
if (ROOT/'splits.json').exists():
    for name,s in read(ROOT/'splits.json').items():
        a,b,c=[set(s[k]) for k in ['fit_defects','validation_defects','target_defects']]
        check('split-disjoint-'+name,not a&b and not a&c and not b&c)
save(ROOT/'implementation-check.json',dict(passed=True,checks=checks,count=len(checks),scope='Synthetic checks and real grouped partition audits; no real model training outcomes.'))
print(json.dumps(dict(passed=True,count=len(checks))))
