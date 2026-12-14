"""Publishable transition audit. No raw source, prompts, host identity or credentials."""
from aris_queue import *
from aris_summary import snapshot
from statistics import median
def record():
    before=read(Q/'before.json');transfer=read(Q/'handoff.json')
    assert sha(Q/'before.json')==transfer['checklist_sha256']
    assert all(sha(X/k)==v for k,v in before.items())
    assert read(Q/'preflight.json')['files']==files()
    events=lines(X/'events.jsonl')
    start=next(e for e in events if e['what']=='aris_handoff')
    jobs=[e for e in events if e['what']=='task_start' and e['job']=='generate-0-2']
    configs=[]
    for job in jobs:
        launch=next(e for e in events if e['what']=='loaded' and e['model']==GEN[0] and e['utc']>job['utc'])
        configs.append(dict(utc=launch['utc'],gpu=job['gpu'],modules=launch['placement'],batch=launch['hardware']['batch']))
    assert len(configs)==2 and configs[0]['utc']<start['utc']<configs[1]['utc']
    b='Jsoup-19';groups=[[],[]]
    for off in range(0,50,2):
        p=data(GEN[0])/'draws'/b/f'{off}.json'
        pair=read(p)
        assert [r['draw'] for r in pair]==[off,off+1]
        assert all(r['microbatch']==2 and r['seed']==int(digest('expand14:'+GEN[0]+':'+b+':'+str(off))[:13],16) for r in pair)
        assert pair[0]['generation_batch_seconds']==pair[1]['generation_batch_seconds']
        groups[int(str(p.relative_to(X)) not in before)].append(dict(start=off,tokens=[r['generated_tokens'] for r in pair],seconds=pair[0]['generation_batch_seconds']))
    for c,g in zip(configs,groups):
        ts=sum(r['seconds'] for r in g)
        c.update(pairs=len(g),median_pair_seconds=median(r['seconds'] for r in g),timed_batch_seconds=ts,draws_per_second=2*len(g)/ts,
                 output_tokens_per_second=sum(sum(r['tokens']) for r in g)/ts,measurements=g)
    progress=snapshot()
    summary=dict(progress=progress,transition=dict(utc=transfer['utc'],verified_files=len(before),draw_pairs=transfer['draw_pairs'],before_sha256=sha(Q/'before.json'),
          bug=b,model=GEN[0],configs=configs,note='Consecutive, different draws on one defect. Diagnostic only. Excludes loading, parsing, restarts and validation.'),
          preflight=read(Q/'preflight.json'),isolated_qa=read(Q/'aris-test.json'))
    save(X/'aris-run-20261214.json',summary)
    print(json.dumps(progress))
    print([{k:v for k,v in item.items() if k!='measurements'} for item in configs])
if __name__=='__main__':record()
