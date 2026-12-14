from shared import *
import importlib.metadata as md
def run():
    assert not (X/'registration.json').exists() and not (X/'pools').exists()
    rows=subjects();spec=read(X/'protocol.json')
    assert len({r['id'] for r in rows})==len(rows)==444
    assert read(X/'smoke-result.json')['ok'] and read(X/'annotations/review.json')['total']==148
    independent=[r for r in rows if r['phase']=='independent']
    assert len(independent)==323
    timing=[]
    for proj,rr in sorted(groups(independent,'project').items()):
        timing.extend(r['id'] for r in sorted(rr,key=lambda r:digest('live14:'+r['id']))[:6])
    assert len(timing)==40
    save(X/'timing-cohort.json',timing)
    q={p:[r['id'] for r in rows if r['phase']==p] for p in ['independent','development','seen_project']}
    blocks=[]
    for phase in ['independent','development']:
        blocks.append(q[phase][:1]);q[phase]=q[phase][1:]
    while any(q.values()):
        for phase,size in [('independent',12),('development',3),('seen_project',2)]:
            if q[phase]:
                blocks.append(q[phase][:size]);q[phase]=q[phase][size:]
    assert sorted(sum(blocks,[]))==sorted(r['id'] for r in rows)
    save(X/'blocks.json',blocks)
    files=[X/s for s in ['protocol.json','subjects.jsonl','timing-cohort.json','blocks.json','roster-audit.json']]+list(X.glob('*.py'))
    files.extend(D/s for s in ['common.py','policy.py','live.py','transfer.py','evaluate.py','semantic.jsonl','historical.jsonl','light.joblib'])
    files.extend(BASE/'full-analysis-code'/s for s in ['full_suite.py','audit_bytecode.py','public_pilot.py'])
    files.append(BASE/'reviewer-response-20261208/compass_model.py')
    for mode in ['single','mean','multi']:files+=list((D/'heads').glob('all-'+mode+'-*.pt'))
    files.extend(HOME/'models'/m/'download-manifest.json' for m in GEN+[MODEL,'bert-base-uncased'])
    files.extend(HOME/'tools/defects4j/framework/projects'/name/'active-bugs.csv' for name in sorted({r['project'] for r in rows}))
    files.append(HOME/'tools/asm/asm-9.7.1.jar')
    heads=[E/'matched'/f'head-{s}.pt' for s in SEEDS]
    paths={str(p.relative_to(HOME)):sha(p) for p in sorted(files)}
    big={str(p.relative_to(HOME)):sha(p) for p in heads}
    save(X/'freeze.json',dict(created_utc=now(),files=paths,weights=big,libraries={m:md.version(m) for m in ['transformers','accelerate','torch','numpy','scikit-learn','javalang']},n_blocks=len(blocks),first_blocks=blocks[:2]))
    print('freeze_sha',sha(X/'freeze.json'),'blocks',len(blocks),'first',blocks[:2])
if __name__=='__main__':run()
