from common import *
from collections import defaultdict,Counter
import numpy as np
from sklearn.metrics import roc_auc_score

TOP=[1,3,5,10,20,30,50]

def ordered_indices(data,scores,indices):
    return sorted(indices,key=lambda i:(not np.isfinite(scores[i]),-float(scores[i]) if np.isfinite(scores[i]) else -float(data[i]['gen_score']),data[i]['id']))

def evaluate(data,scores,bugs):
    groups=defaultdict(list);bugs=set(bugs)
    for i,r in enumerate(data):
        if r['defect'] in bugs:groups[r['defect']].append(i)
    records=[]
    for bug,ix in sorted(groups.items()):
        order=ordered_indices(data,scores,ix)
        ranks=[j+1 for j,i in enumerate(order) if data[i]['correct']==1]
        records.append(dict(defect=bug,project=data[ix[0]]['project'],pool_size=len(ix),
            known_correct=len(ranks),unknown=sum(data[i]['correct'] is None for i in ix),
            correct_ranks=ranks,first_rank=min(ranks) if ranks else None,rr=1/min(ranks) if ranks else 0.,
            top_status={str(k):dict(Counter(data[i]['status'] for i in order[:k])) for k in TOP},
            top_unknown={str(k):sum(data[i]['correct'] is None for i in order[:k]) for k in TOP}))
    positive=[r for r in records if r['known_correct']]
    result=dict(defects=len(records),known_repairable=len(positive),known_correct_candidates=sum(r['known_correct'] for r in records),
        mrr_known_repairable=float(np.mean([r['rr'] for r in positive])) if positive else None,
        mrr_all_defects=float(np.mean([r['rr'] for r in records])) if records else None,
        hits={str(k):sum(r['first_rank'] is not None and r['first_rank']<=k for r in records) for k in TOP})
    for name,predicate in [('passing',lambda r:r['status']=='passed'),('compilable',lambda r:r['status'] in ('passed','tests_failed')),('full',lambda r:True)]:
        ii=[i for ix in groups.values() for i in ix if data[i]['correct'] in (0,1) and predicate(data[i]) and np.isfinite(scores[i])]
        labels=[data[i]['correct'] for i in ii]
        result[name+'_auc']=float(roc_auc_score(labels,[scores[i] for i in ii])) if len(set(labels))==2 else None
        result[name+'_known_count']=len(ii)
    result['per_project']={p:dict(defects=sum(r['project']==p for r in records),known_repairable=sum(r['project']==p for r in positive),
        mrr_known_repairable=float(np.mean([r['rr'] for r in positive if r['project']==p])) if any(r['project']==p for r in positive) else None) for p in sorted({r['project'] for r in records})}
    return result,records

def retention(data,scores,split,goals=(.9,.95,.99)):
    _,dev=evaluate(data,scores,split['validation_defects'])
    _,target=evaluate(data,scores,split['target_defects'])
    den=sum(x['known_correct'] for x in dev);out=[]
    for goal in goals:
        selected=None
        for k in range(1,max([x['pool_size'] for x in dev]+[0])+1):
            if den and sum(sum(v<=k for v in x['correct_ranks']) for x in dev)/den>=goal:
                selected=k;break
        def stat(rr):
            positives=sum(x['known_correct'] for x in rr);bugs=sum(bool(x['known_correct']) for x in rr)
            kept=sum(sum(v<=selected for v in x['correct_ranks']) for x in rr) if selected is not None else 0
            hit=sum(x['first_rank'] is not None and x['first_rank']<=selected for x in rr) if selected is not None else 0
            return dict(known_correct_patch_retention=kept/positives if positives else None,known_correct_kept=kept,known_correct_total=positives,
                        known_repairable_defect_coverage=hit/bugs if bugs else None,known_repairable_defects=bugs,
                        selected_candidates=sum(min(selected,x['pool_size']) for x in rr) if selected is not None else None)
        out.append(dict(goal=goal,k=selected,development=stat(dev),target=stat(target),selection='development labels only'))
    return out

def paired(left,right):
    aa={r['defect']:r for r in left};bb={r['defect']:r for r in right};assert set(aa)==set(bb)
    bugs=sorted(k for k in aa if aa[k]['known_correct'])
    d=np.array([aa[k]['rr']-bb[k]['rr'] for k in bugs])
    if not len(d):return dict(defects=0,mean=None,descriptive95=None)
    boot=np.random.default_rng(20261208).choice(d,(3000,len(d))).mean(1)
    return dict(defects=len(d),mean=float(d.mean()),descriptive95=np.quantile(boot,[.025,.975]).tolist())
