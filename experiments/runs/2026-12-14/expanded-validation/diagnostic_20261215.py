"""Checkpointed progress. Restrict interim comparisons to the diagnostic development split."""
from aris_queue import *
from aris_summary import snapshot
from analysis14 import analyse
verify()
z=snapshot()
state=read(Q/'queue_state.json')['jobs']
common=[i for i in range(len(blocks)) if all(state[f'{op}-{k}-{i}']['status']=='completed' for op in ['generate','predict','validate','evidence'] for k in range(2))]
ind={r['id'] for r in subjects() if r['phase']=='independent'}
both=set(b for i in common for b in blocks[i] if b in ind)
scope=dict(blocks=common,independent_assigned=len(both),generators={})
positive=set();extended=set()
for name in GEN:
 root=data(name)
 g=[read(root/'generation'/(b+'.json')) for b in sorted(both)]
 raw=[r for i in common for r in lines(root/'validated'/f'{i}.jsonl') if r['defect'] in both]
 supp=[r for i in common for r in lines(root/'supplement'/f'{i}.jsonl') if r['defect'] in both]
 assert sorted(r['id'] for r in raw)==sorted(c for b in g for c in b['ids'])==sorted(r['id'] for r in supp)
 a=[r['defect'] for r in raw if r['correct']==1];b=[r['defect'] for r in supp if r['correct']==1]
 positive.update(a);extended.update(b)
 scope['generators'][name]=dict(draws=sum(r['draws'] for r in g),parsed=sum(r.get('counts',{}).get('parsed',0) for r in g),unique_validated=len(raw),statuses=collections.Counter(r['status'] for r in raw),exact=collections.Counter(a),including_compiled_evidence=collections.Counter(b),unresolved_passing=sum(r['status']=='passed' and r['correct'] is None for r in supp))
scope.update(distinct_defects_with_exact=len(positive),distinct_including_compiled=len(extended))
old=read(BASE/'full-target-timing-20261209/summary.json')
timing=dict(utc=old['utc'],finished=old['finished'],expected=old['expected'],baseline='generation score',paired=[{k:v for k,v in r.items() if k!='pairs'} for r in old['paired'] if r['stratum']=='all_target'])
z['previous_exploratory_cold_timing']=timing
z['common_independent']=scope
z['errors_since_handoff']=[{k:e.get(k) for k in ('utc','job','attempt','rc','retry')} for e in lines(X/'events.jsonl') if e['what']=='task_error' and e['utc']>read(Q/'handoff.json')['utc']]
dev={r['id'] for r in subjects() if r['phase']=='development'}
db=[i for i in common if set(blocks[i])<=dev]
dbugs={b for i in db for b in blocks[i]}
assert dbugs and not dbugs & ind
z['development_only']={'common_blocks':db,'generators':{}}
for name in GEN:
 root=data(name)
 pred=[r for i in db for r in lines(root/'predictions'/f'{i}.jsonl')]
 assert {r['defect'] for r in pred}==dbugs and len(pred)==11*len(dbugs)
 results={}
 for kind in ['validated','supplement']:
  raw=[r for i in db for r in lines(root/kind/f'{i}.jsonl')]
  truth={r['id']:r for r in raw}
  assert len(raw)==len(truth) and {r['defect'] for r in raw}<=dbugs
  with tempfile.TemporaryDirectory(prefix='dev-progress-',dir=X) as tmp:
   dst=Path(tmp)
   analyse(pred,truth,dbugs,dst)
   r=read(dst/'metrics.json')
   r['comparisons']={k:v for k,v in r['comparisons'].items() if k in ('multi-vs-single','gate_cost-vs-light_cost')}
   results[kind]=r
 z['development_only']['generators'][name]=results
z['scope']='Snapshot of operational metrics on all splits. Ranking and cost replay only for common completed development blocks. Supplementary compiled matches separate. No held-out comparisons. The prior cold timing is a different experiment.'
save(X/'progress-20261215-17h.json',z)
print(z['utc'],z['queue_counts'],z['active'],z['totals'],z['errors_since_handoff'][-3:])
print(scope)
print(timing)
for n,ds in z['development_only']['generators'].items():
 for k,r in ds.items():
  print(n,k,r['defects'],r['known_repairable'],r['positives'],[(a,round(v['mrr'] or 0,4),v['resident180'],v['resident600']) for a,v in r['metrics'].items() if a in ('generation','light','multi','mean','single','light_compass406','light_cost','gate_cost')])
  print(r['comparisons']['multi-vs-single']['rr'],r['comparisons']['gate_cost-vs-light_cost']['resident600'])
