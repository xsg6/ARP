from common import *
from collections import defaultdict
import numpy as np
from sklearn.metrics import roc_auc_score
verify_frozen();data=rows();byid={r['id']:r for r in data};groups=defaultdict(list)
for r in data:
 if r['split']=='test':groups[r['defect']].append(r)
meta=read(ROOT/'features/entropy-qwen7-adapted.json');scores={r['id']:r.get('entropy_delta') for r in meta}
def ranked(score):
 out=[]
 for bug,rs in sorted(groups.items()):
  order=sorted(rs,key=lambda r:(score.get(r['id']) is None,-score.get(r['id']) if score.get(r['id']) is not None else -r['gen_score'],r['id']))
  rank=next((i+1 for i,r in enumerate(order) if r['correct']==1),None)
  out.append(dict(defect=bug,known_correct=sum(r['correct']==1 for r in rs),rank=rank,rr=0 if rank is None else 1/rank,candidates=len(rs),unsupported=sum(score.get(r['id']) is None for r in rs)))
 return out
entropy=ranked(scores);valid=[r for r in data if r['split']=='test' and r['status']=='passed' and r['correct'] in (0,1) and scores.get(r['id']) is not None]
comparisons=[]
for label,path in [('qwen7_supervised',ROOT/'results/instruct/large-scores.jsonl'),('projected_qwen7',ROOT/'results/instruct/equal_edit_large-scores.jsonl'),('projected_deepseek',ROOT/'results/deepseek/equal_edit_large-scores.jsonl')]:
 values=[json.loads(s) for s in path.read_text().splitlines()];rank=ranked({r['id']:r['score'] if r['supported'] else None for r in values})
 comparisons.append(dict(name=label,records=rank))
 comparisons[-1]['seeds']=5
comparisons.insert(0,dict(name='qwen7_adapted_entropy_delta',records=entropy,seeds=0,passing_known_auc=float(roc_auc_score([r['correct'] for r in valid],[scores[r['id']] for r in valid])) if len({r['correct'] for r in valid})==2 else None,passing_known_candidates=len(valid)))
ods=[json.loads(s) for s in (ROOT/'ods/scores.jsonl').read_text().splitlines()]
comparisons.append(dict(name='ods_retrained_probability',records=ranked({r['id']:r['score'] if r['supported'] else None for r in ods}),seeds=5))
comparisons.append(dict(name='generation_score',records=ranked({r['id']:r['gen_score'] for r in data}),seeds=0))
lookup={x['name']:{r['defect']:r for r in x['records']} for x in comparisons};pairs=[]
for a,b in [('qwen7_supervised','qwen7_adapted_entropy_delta'),('projected_deepseek','projected_qwen7')]:
 bugs=[k for k,r in lookup[a].items() if r['known_correct']];d=np.array([lookup[a][k]['rr']-lookup[b][k]['rr'] for k in bugs])
 boot=np.random.default_rng(81208).choice(d,(3000,len(d))).mean(1)
 pairs.append(dict(left=a,right=b,defects=len(d),mean_rr_difference=float(d.mean()),descriptive_95=np.quantile(boot,[.025,.975]).tolist()))
save(ROOT/'results/external-adaptation-comparison.json',dict(scope='Qwen causal entropy adaptation and equal-head-width model-family comparison on the same reconstructed pool; not native InCoder or independent confirmation.',methods=comparisons,paired=pairs))
