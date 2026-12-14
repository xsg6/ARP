"""Operational snapshot. No early ranking comparisons on the held-out projects."""
from shared import *
def snapshot():
    info=dict(utc=now(),controls=read('controls-status.json'),queue=read('status.json'),generators={},empty_defects=[])
    cohorts=subjects()
    for name in GEN:
        root=data(name)
        g=[read(p) for p in (root/'generation').glob('*.json')]
        v=[read(p) for p in (root/'validation').glob('*.json')]
        confirmed={r['id']:r for p in (root/'supplement').glob('*.jsonl') for r in lines(p)}
        group={}
        for phase in ['independent','development','seen_project']:
            subset=[r for r in g if r['phase']==phase]
            completed=[r for r in v if r['phase']==phase]
            rows=[r for q in completed for r in q['records']]
            assert len(set(r['id'] for r in rows))==len(rows)
            pos=[r for r in rows if r['correct']==1]
            supp=[confirmed[r['id']] for r in rows if r['id'] in confirmed]
            extended=[r for r in supp if r['correct']==1]
            group[phase]=dict(assigned=sum(c['phase']==phase for c in cohorts),generation_closed=len(subset),
                draws=sum(r['draws'] for r in subset),parsed=sum(r.get('counts',{}).get('parsed',0) for r in subset),
                unique=sum(r['unique'] for r in subset),generation_status=collections.Counter(r['status'] for r in subset),
                validation_closed=len(completed),validated_candidates=len(rows),statuses=collections.Counter(r['status'] for r in rows),
                exact_matches=len(pos),defects_with_exact=len({r['defect'] for r in pos}),
                supplementary_checked=len(supp),supplementary_including_exact=len(extended),defects_with_supplementary=len({r['defect'] for r in extended}))
        info['generators'][name]=group
    p=data(GEN[1]);path=p/'predictions/2.jsonl'
    if path.exists() and (X/'logs/predict-1-2.done.json').exists():
        rows=lines(path);ids=read('blocks.json')[2]
        assert len(rows)==len(ids)*11
        for b in ids:
            spec=read(p/'generation'/(b+'.json'))
            calls=[r for r in rows if r['defect']==b]
            assert len(set(r['arm'] for r in calls))==len(calls)==11
            for r in calls:
                assert sorted(r['order'])==sorted(spec['ids']) and set(r['audit']['scores'])==set(spec['ids'])
            if not spec['ids']:info['empty_defects'].append(b)
        assert read('empty-recovery.json')['validated_block_sha']==sha(p/'validated/2.jsonl')
        info['recovery']=dict(completed=True,scored_rows=len(rows),unchanged_validation=True,block=2,defects=len(ids))
    else:info['recovery']=dict(completed=False)
    old=read(BASE/'full-target-timing-20261209/summary.json')
    info['previous_timing']={k:old[k] for k in ['finished','expected','statuses','utc']}
    info['previous_timing']['paired']=[{k:v for k,v in row.items() if k!='pairs'} for row in old['paired'] if row['stratum']=='all_target' and row['method']=='primary-full-fusion-10-attention-rank']
    save(X/'progress-20261214-evening.json',info)
    print(json.dumps(info))
if __name__=='__main__':snapshot()
