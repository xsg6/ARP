"""Paired, development-only diagnostics. Never upgrades tuning results to test evidence."""
import argparse,csv,gzip,hashlib,json,re
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from transformers import AutoTokenizer

def read(p):return [json.loads(s) for s in p.read_text().splitlines()]
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')

def ranks(rows,scores):
    groups=defaultdict(list)
    for r in rows:groups[r['defect']].append(r)
    return {bug:next((i+1 for i,r in enumerate(sorted(rs,key=lambda r:(-scores[r['id']],r['id']))) if r['correct']==1),None) for bug,rs in groups.items()}

def paired(a,b,keys,replicates=10000):
    delta=np.asarray([a[k]-b[k] for k in keys],dtype=float)
    rng=np.random.default_rng(571207);strata=defaultdict(list)
    for i,k in enumerate(keys):strata[k.split('-')[0]].append(i)
    sample=np.zeros(replicates)
    for indices in strata.values():sample+=delta[rng.choice(indices,(replicates,len(indices)))].sum(1)
    return dict(defects=len(keys),sum_difference=float(delta.sum()),mean_difference=float(delta.mean()),
        bootstrap_95_sum_interval=np.quantile(sample,[.025,.975]).tolist(),
        wins=int((delta>0).sum()),losses=int((delta<0).sum()),ties=int((delta==0).sum()),
        changed_defects={k:float(d) for k,d in zip(keys,delta) if d},
        inference='Exploratory, fixed selected configurations; project-stratified paired defect bootstrap. Does not account for tuning or multiple comparisons.')

def run(a):
    rows=[r for r in read(a.previous/'pool-v2/manifest.jsonl') if r['split']!='test']
    assert len(rows)==4828 and len({r['defect'] for r in rows})==198
    bybug=defaultdict(list)
    for r in rows:bybug[r['defect']].append(r)
    oracle={b:min(r['seconds'] for r in rs if r['correct']==1) for b,rs in bybug.items() if any(r['correct']==1 for r in rs)}
    audit=dict(candidates=len(rows),defects=len(bybug),known_correct_candidates=sum(r['correct']==1 for r in rows),
        unknown_candidates=sum(r['correct'] is None for r in rows),known_repairable_defects=len(oracle),
        fastest_correct_validation_quantiles=np.quantile(list(oracle.values()),[0,.25,.5,.75,1]).tolist(),
        oracle_feasible={str(s):sum(t<=s for t in oracle.values()) for s in (30,60,120,240,480)},
        note='Oracle lower execution cost only: no extraction, setup stalls or uncertainty. Not a deployable baseline.')
    save(a.output/'budget-feasibility.json',audit)
    tok=AutoTokenizer.from_pretrained(a.models/'Qwen2.5-Coder-1.5B',local_files_only=True)
    detail=[]
    for r in rows:
        enc=tok(r['patch'],add_special_tokens=False,return_offsets_mapping=True);length=len(enc['input_ids'])
        pos=(np.maximum(1,np.arange(1,11)*length//10)-1).tolist()
        headers=[(m.start(),m.end()) for m in re.finditer(r'^// region \d+: [^\n]*\n',r['patch'],re.MULTILINE)]
        header_positions=sum(any(start<=enc['offset_mapping'][i][0]<end for start,end in headers) for i in pos)
        detail.append(dict(id=r['id'],defect=r['defect'],tokens=length,unique_prefixes=len(set(pos)),
            header_positions=header_positions,has_region_header=bool(headers),correct=r['correct']))
    save(a.output/'prefix-audit.json',dict(scope='Development Qwen tokenizer audit, no re-encoding or outcome-based filtering',
        candidates=len(detail),positions=10*len(detail),positions_on_region_headers=sum(r['header_positions'] for r in detail),
        candidates_with_region_headers=sum(r['has_region_header'] for r in detail),
        candidates_with_duplicate_positions=sum(r['unique_prefixes']<10 for r in detail),
        known_correct_with_duplicate_positions=sum(r['correct']==1 and r['unique_prefixes']<10 for r in detail),
        known_correct_token_quantiles=np.quantile([r['tokens'] for r in detail if r['correct']==1],[0,.25,.5,.75,1]).tolist()))
    with gzip.open(a.output/'prefix-candidate-audit.jsonl.gz','wt') as f:
        for r in detail:f.write(json.dumps(r)+'\n')
    scores={'generation':{r['id']:r['gen_score'] for r in rows}};folders={}
    for root in ('scores','hard-negative-scores','calibration-ablation'):
        for p in (a.output/root).glob('*/predictions.csv'):
            pred=list(csv.DictReader(p.open()));scores[p.parent.name]={r['id']:float(r['p']) for r in pred};folders[p.parent.name]=p.parent
    all_ranks={name:ranks(rows,p) for name,p in scores.items()};keys=sorted(oracle)
    comparisons=[]
    pairs=[('fusion-generated','generation'),('fusion-generated','legacy-fusion'),('fusion-generated','last-generated'),
        ('fusion-reference','fusion-generated'),('hard-fusion3','hard-last'),('hard-fusion5','hard-last'),('hard-fusion10','hard-last')]
    for left,right in pairs:
        for k in (1,3,5,10,20):
            aa={b:int(all_ranks[left][b]<=k) for b in keys};bb={b:int(all_ranks[right][b]<=k) for b in keys}
            comparisons.append(dict(left=left,right=right,metric='top_'+str(k),**paired(aa,bb,keys)))
    members=[]
    for name,p in folders.items():
        if not (p/'members.npz').exists():continue
        cache=np.load(p/'members.npz',allow_pickle=False)
        if 'ids' not in cache:continue
        for i,values in enumerate(cache['members']):
            rr=ranks(rows,dict(zip(cache['ids'].tolist(),values)))
            members.append(dict(model=name,member=i,retained_at_k={str(k):sum(rr[b]<=k for b in keys) for k in (1,3,5,10,20)}))
    save(a.output/'ranking-paired.json',comparisons);save(a.output/'member-ranking.json',members)
    save(a.output/'ranking-by-defect.json',all_ranks)
    outcomes={};summaries=[];selections=[]
    for directory in ('development-evaluation','hard-negative-evaluation'):
        p=a.output/directory
        assert (p/'complete.json').exists(),str(p)
        selections.extend(json.loads((p/'selection.json').read_text()))
        summaries.extend(json.loads((p/'summary.json').read_text()))
        with gzip.open(p/'selected-outcomes.jsonl.gz','rt') as stream:
            for line in stream:
                r=json.loads(line)
                if r['feature_charged'] and r['rule']=='first':outcomes[(r['model'],r['policy'],r['budget'],r['defect'])]=r
    paired_policy=[];bugs=sorted(bybug)
    for name in folders:
        for budget in (60,120,240,480):
            for control in ('matched_no_uncertainty','best_development_cost','entropy_control','shuffled_control','generation'):
                aa={b:outcomes[(name,'joint',budget,b)] for b in bugs};bb={b:outcomes[(name,control,budget,b)] for b in bugs}
                comparison=paired({b:r['correct_lower'] for b,r in aa.items()},{b:r['correct_lower'] for b,r in bb.items()},bugs)
                low=high=0
                for b in bugs:
                    x,y=aa[b],bb[b]
                    if x['returned_id']==y['returned_id']:continue
                    low+=x['correct_lower']-y['correct_upper'];high+=x['correct_upper']-y['correct_lower']
                paired_policy.append(dict(model=name,budget=budget,control=control,unknown_label_delta_bounds=[low,high],**comparison))
    save(a.output/'scheduling-paired.json',paired_policy)
    main=[r for r in summaries if r['budget']==240 and r['feature_charged'] and r['rule']=='first']
    save(a.output/'main-budget-summary.json',main)
    concise=[]
    for r in selections:
        concise.append(dict(model=r['model'],selected_joint=r['selected_joint']['policy'],
            lower_correct_curve=[b['correct_lower'] for b in r['selected_joint']['by_budget']],
            no_uncertainty_curve=[b['correct_lower'] for b in r['selected_cost']['by_budget']],
            shuffle_curve=[b['correct_lower'] for b in r['shuffled_control']['by_budget']]))
    save(a.output/'selection-overview.json',concise)
    print(json.dumps({'feasibility':audit,'selection_overview':concise},ensure_ascii=True))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('previous','output','models'):p.add_argument(k,type=Path)
    run(p.parse_args())
