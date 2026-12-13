from common import *
import ast
for p in ROOT.glob('*.py'):ast.parse(p.read_text())
verify()
from policy import *
from evaluate import replay_one,summarize
from transfer import convert,prompt
from sklearn.metrics import roc_auc_score
fs=fullsuite()
audit=read(ROOT/'audit.json')
assert audit['training_overlap_defects']==audit['training_overlap_normalized_windows']==0
assert all(len(x['classes'])==2 for x in audit['semantic_dedup']['fit'].values())
assert len(read(ROOT/'new-cohort.json'))==78
data=lines(ROOT/'historical.jsonl')
class Pass:
    def predict_proba(self,x):
        s=np.asarray([0.8-i*.01 for i in range(len(x))]);return np.stack([1-s,s],axis=1)
class Cost:
    def predict(self,x):return np.log1p(np.arange(len(x))[::-1]+1.)
rows=[public_input(r) for r in data[:8]]
def cb(rr,m):return np.arange(len(rr))/len(rr)
for arm in ARMS:
    order,d=schedule(rows,arm,(Pass(),Cost(),.5),cb)
    assert set(order)=={r['id'] for r in rows} and len(order)==8
    assert d['calls']==(5 if arm.startswith('gate') else 8 if arm in ['single','mean','multi'] else 0)
    if arm.startswith('gate'):assert schedule(rows,arm,(Pass(),Cost(),.001),cb)[1]['calls']==0
try:schedule([dict(rows[0],correct=1)],'light',(Pass(),Cost(),.5),cb)
except AssertionError:pass
else:raise AssertionError('label leakage')
truth={str(i):dict(seconds=10,status='passed',correct=v) for i,v in enumerate([None,1,0])}
z=replay_one(list(truth),truth,2,21)
assert not z['hit'] and z['unknown_pass'] and z['deadline_interruption']=='1'
assert replay_one(list(truth),truth,2,32)['attempted']==3
assert not replay_one(list(truth),truth,33,32)['hit']
for m in ['single','multi','mean']:
    net=Head(m,12);v=torch.randn(6,10,12);y=net(v)
    assert y.shape==(6,) and torch.isfinite(y).all()
    y.mean().backward()
    if m=='multi':assert net.att[0].weight.grad.norm().item()>0
    if m=='single':
        a=v.clone();a[:,:9]=0;assert torch.allclose(net(a),y)
for c in data[:20]:
    item=read(POOL/'candidate-spool'/(c['id']+'.json'))
    assert convert(item)['window']==c['window'],c['id']
from transformers import AutoTokenizer
for model in GEN:
    tok=AutoTokenizer.from_pretrained(HOME/'models'/model,local_files_only=True)
    inp=tok.apply_chat_template([{'role':'user','content':prompt(fs,item)}],add_generation_prompt=True,tokenize=True,return_tensors='pt',return_dict=True)
    assert inp.input_ids.shape[1]>0
save(ROOT/'preflight.json',dict(passed=True,utc=now(),checks=['syntax and frozen input digests','semantic defect and window isolation','binary training labels in all arms','78 independent project IDs','all 9 schedules permute every candidate','gate cap and bypass','label leakage guard','unknown, deadline and no oracle stop','pooling shapes, gradients and last position invariance','historical vs transfer window parity on 20 records','two native generator chat templates']))
print('preflight OK')
