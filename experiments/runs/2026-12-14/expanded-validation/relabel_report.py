"""Post hoc reassessment of previous pools. No scores are fitted or adjusted."""
from shared import *
def summary(rows,tag):
    by=groups(rows);ret={}
    for method in ['generation','light','single','mean','multi','gate_cost','light_cost','light_compass406','entropy']:
        ranks=[]
        for b,rr in sorted(by.items()):
            def key(r):
                value=r['scores'][method]
                return (value is None,-(r['scores']['generation'] if value is None else value),r['id'])
            ordered=sorted(rr,key=key)
            positives=[i+1 for i,r in enumerate(ordered) if r['correct']==1]
            if positives:ranks.append(positives[0])
        ret[method]=dict(mrr=sum(1/i for i in ranks)/len(ranks) if ranks else None,top1=ranks.count(1),top5=sum(i<=5 for i in ranks))
    return dict(pool=tag,n=len(rows),known_correct=sum(r['correct']==1 for r in rows),repairable=len(set(r['defect'] for r in rows if r['correct']==1)),unknown_passing=sum(r['status']=='passed' and r['correct'] is None for r in rows),metrics=ret)
review=lines(X/'annotations/reviewed.jsonl');info={}
for tag in ['historical']+GEN:
    src=E/tag/'rank-inputs.jsonl'
    rows=[r for r in lines(src) if r['part']=='target']
    old=summary(rows,tag);seen=[]
    lookup={r['id']:r for r in review if r['source']==tag and r['correct'] is not None}
    for r in rows:
        if r['id'] in lookup:
            assert r['status']=='passed' and r['correct'] is None
            change=lookup[r['id']]
            assert r['defect']==change['defect']
            r['correct']=change['correct'];seen.append(r['id'])
    after=summary(rows,tag)
    info[tag]=dict(original=old,supplemental=after,source_sha256=sha(src),updated_ids=seen)
    print(tag,[(x['known_correct'],x['repairable'],x['unknown_passing'],round(x['metrics']['multi']['mrr'] or 0,5)) for x in (old,after)])
assert sum(len(a['updated_ids']) for a in info.values())==13
save(X/'annotations/prior-relabel.json',dict(utc=now(),review_sha256=sha(X/'annotations/reviewed.jsonl'),pools=info,scope='Exploratory review on existing pools only. No retraining and no new executions of the benchmark suite. Defect denominators can change.'))
