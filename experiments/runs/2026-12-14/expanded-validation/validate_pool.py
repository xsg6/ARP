from shared import *
from evidence import setup,verdict
import live
from transfer import convert
from concurrent.futures import ThreadPoolExecutor,as_completed
live.ROOT=X/'archive-work'
dirs(live.ROOT,'live-work')
def check(name,row):
    b=row['id'];root=data(name);p=root/'validation'/(b+'.json')
    if p.exists():return read(p)
    entry=read(root/'generation'/(b+'.json'));out=[]
    for cid in entry['ids']:
        c=read(root/'spool'/(cid+'.json'))
        assert c['id']==cid and c['defect']==b
        checkpoint=root/'evidence'/(cid+'.json')
        if not checkpoint.exists():
            t=root/'validation-logs'/cid;attempts=[]
            for trial in [1,2]:
                cp=t/f'attempt-{trial}.json'
                if not cp.exists():
                    a=live.validate(c,t/str(trial),time.monotonic()+180,fs)
                    save(cp,a)
                a=read(cp);attempts.append(a)
                if a['status'] not in ('checkout_failed','test_harness_error','checkout_timeout','apply_failed'):break
            label=None;reason='unresolved'
            if a['status']=='passed':
                ref=read(reference_root(row)/'references'/(b+'.json'))['replacements']
                if exact(c,ref):label=1;reason='passing_exact_reference'
            elif a['status'] in ('compile_failed','tests_failed'):label=0;reason='validation_rejected'
            save(checkpoint,dict(id=cid,defect=b,correct=label,label_basis=reason,status=a['status'],seconds=sum(v['wall_seconds'] for v in attempts),attempts=len(attempts),utc=now()))
        summary=read(checkpoint)
        out.append(dict(**convert(c),**{k:v for k,v in summary.items() if k not in ('id','defect')}))
    result=dict(defect=b,phase=row['phase'],status=entry['status'],candidates=len(out),utc=now(),records=out)
    save(p,result);return result
def run(name,block):
    ids=read(X/'blocks.json')[block];rows=[r for r in subjects() if r['id'] in ids]
    root=data(name);dirs(root,'evidence','validation','validated','validation-logs')
    with ThreadPoolExecutor(max_workers=3) as pool:
        done=[]
        for future in as_completed([pool.submit(check,name,r) for r in rows]):
            rec=future.result();done.append(rec)
            log('validated',tag=name,block=block,defect=rec['defect'],candidates=rec['candidates'])
    assert {r['defect'] for r in done}==set(ids)
    out=[x for r in sorted(done,key=lambda r:r['defect']) for x in r['records']]
    assert len({r['id'] for r in out})==len(out)
    jsonl(root/'validated'/f'{block}.jsonl',out)
    save(root/'validated'/f'{block}.json',dict(utc=now(),defects=len(ids),candidates=len(out),statuses=collections.Counter(r['status'] for r in out),sha256=sha(root/'validated'/f'{block}.jsonl')))
def enrich(name,block):
    root=data(name);rows=lines(root/'validated'/f'{block}.jsonl')
    args=setup(root/'compiled')
    inventory={r['id']:r for r in subjects()}
    for r in rows:
        if r['status']!='passed' or r['correct'] is not None:continue
        path=args.output/'labels'/(r['id']+'.json')
        if not path.exists():
            c=read(root/'spool'/(r['id']+'.json'))
            ref=read(reference_root(inventory[r['defect']])/'references'/(r['defect']+'.json'))['replacements']
            save(path,verdict(c,ref,args))
        v=read(path)
        r.update(correct=v['correct'],label_basis=v['basis'])
    jsonl(root/'supplement'/f'{block}.jsonl',rows)
    log('evidence_ready',tag=name,block=block)
if __name__=='__main__':
    name=sys.argv[1];block=int(sys.argv[2])
    if sys.argv[3]=='primary':run(name,block)
    else:enrich(name,block)
