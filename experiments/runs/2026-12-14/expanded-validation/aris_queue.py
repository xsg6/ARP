"""ARIS on TYY. Manifest checks around the original supervisor and its stage cache."""
from shared import *
import jobs,supervisor,shlex,threading
manifest=read(X/'aris-manifest.json')
Q=X/'experiment_queue'/manifest['run_id']
blocks=read(X/'blocks.json')
spec={p['name']:dict(**p['jobs'][0],depends_on=p['depends_on']) for p in manifest['phases']}
assert X==Path(manifest['cwd']) and len(spec)==630 and len(blocks)==77 and __debug__
assert all(k==v['id'] and v['expected_output']==f'logs/{k}.done.json' for k,v in spec.items())
original=jobs.placement
mu=threading.RLock()
state={}
def placement(large,attempt):
    if attempt:time.sleep(manifest['oom_retry']['delay'])
    if not large or attempt>=3:return original(large,attempt)
    cards=gpu()
    visible=[c for c in cards if c['free']>=2650+attempt*220]
    if attempt and len(visible)>1 and visible[1]['free']>=5000:
        visible[0],visible[1]=visible[1],visible[0]
    chosen=[]
    for c in visible:
        chosen.append(c)
        if len(chosen)>=5 or sum(z['free']-2300 for z in chosen)>=17400:break
    return dict(cards=cards,chosen=chosen,cuda=','.join(x['uuid'] for x in chosen),
                reserve=2700+attempt*450,batch=2 if not attempt and chosen else 1)
def canonical(args):
    return [{'score.py':'score_empty.py','generate.py':'aris_generate.py'}.get(args[0],args[0]),*args[1:]]
def verify_result(key):
    p=X/spec[key]['expected_output']
    meta=read(p)
    assert meta['rc']==0 and meta['job']==key and ['python']+canonical(meta['args'])==shlex.split(spec[key]['cmd']),key
    args=meta['args'];tag=args[1];root=data(tag);stage=key.split('-')[0]
    if stage=='report':
        folder=X/'results'/args[2]/tag/args[3]
        metrics=read(folder/'metrics.json')
        assert len(metrics['metrics'])==11 and metrics['defects']==sum(s['phase']==args[2] for s in subjects())
        assert len(lines(folder/'by-defect.jsonl'))==metrics['defects']*11
        return sha(folder/'metrics.json')
    if stage=='wall':
        folder=X/'timing'/'live'/tag/'cold'
        assert len(read(folder/'paired.json'))==3 and len(list((folder/'jobs').glob('*.json')))==4*len(read(X/'timing-cohort.json'))
        return sha(folder/'paired.json')
    i=args[2];bugs=blocks[int(i)];ids={};checks=[]
    for b in bugs:
        path=root/'generation'/(b+'.json')
        rec=read(path);ids[b]=rec['ids']
        assert rec['defect']==b and rec['model']==tag and rec['unique']==len(set(ids[b]))==len(ids[b])
        assert rec['draws']=={'generated':50,'prompt_too_long':0,'ineligible':0}[rec['status']]
        if not rec['draws']:assert not ids[b]
        if stage=='generate':
            checks.append(sha(path))
            for off in range(0,rec['draws'],2):
                pairs=read(root/'draws'/b/f'{off}.json')
                assert [d['draw'] for d in pairs]==[off,off+1]
            assert all((root/'spool'/(cid+'.json')).is_file() for cid in ids[b])
    if stage=='generate':return digest(''.join(checks))
    if stage=='predict':
        path=root/'predictions'/f'{i}.jsonl';rows=lines(path)
        assert len(rows)==11*len(bugs)
        for b in bugs:
            preds=[r for r in rows if r['defect']==b]
            assert len(set(r['arm'] for r in preds))==len(preds)==11
            assert all(sorted(r['order'])==sorted(ids[b]) and set(r['audit']['scores'])==set(ids[b]) for r in preds)
    else:
        path=root/('validated' if stage=='validate' else 'supplement')/f'{i}.jsonl'
        rows=lines(path)
        assert sorted((r['defect'],r['id']) for r in rows)==sorted((b,cid) for b in bugs for cid in ids[b])
        if stage=='validate':assert read(path.with_suffix('.json'))['sha256']==sha(path)
        else:
            source=lines(root/'validated'/path.name)
            assert [(r['id'],r['seconds'],r['status']) for r in rows]==[(r['id'],r['seconds'],r['status']) for r in source]
    return sha(path)
def persist():
    with mu:
        save(Q/'queue_state.json',dict(utc=now(),pid=os.getpid(),run_id=manifest['run_id'],
             counts=collections.Counter(r['status'] for r in state.values()),jobs=state))
def refresh():
    with mu:
        for k,v in state.items():
            if v['status']!='running':continue
            p=X/'logs'/f'{k}.json'
            if p.exists():
                info=read(p)
                if info['utc']>=v['started']:
                    v.update(pid=info['pid'],attempt=info['attempt'],log=info['log'],gpu=[x['index'] for x in info['resource'].get('chosen',[])])
        persist()
def bootstrap():
    verify()
    assert read(X/'registration.json')['commit']==manifest['frozen_commit']==read(X/'empty-recovery.json')['frozen_commit']
    for f,s in read(X/'empty-recovery.json')['patch'].items():assert sha(X/f)==s
    assert read(X/'empty-regression.json')['passed'] and read(X/'smoke-result.json')['ok']
    assert read(X/'controls-status.json')['completed']==444
    Q.mkdir(parents=True,exist_ok=True)
    path=Q/'manifest.json'
    if not path.exists():path.write_bytes((X/'aris-manifest.json').read_bytes())
    assert sha(path)==sha(X/'aris-manifest.json')
    old=read(Q/'queue_state.json')['jobs'] if (Q/'queue_state.json').exists() else {}
    out={}
    for k,s in spec.items():
        out[k]=dict(status='pending',expected_output=s['expected_output'])
        p=X/s['expected_output']
        if p.is_file():
            actual=verify_result(k)
            if old.get(k,{}).get('status')=='completed':assert old[k]['sha256']==actual,k
            info=read(p)
            out[k].update(status='completed',sha256=actual,end=info['end'],duration=info['duration'],attempt=info['attempt'])
        else:assert old.get(k,{}).get('status')!='completed',k
    assert all(out[d]['status']=='completed' for k,v in out.items() if v['status']=='completed' for d in spec[k]['depends_on'])
    with mu:state.clear();state.update(out)
    return sum(j['status']=='completed' for j in out.values())
def dispatch(key,args,**kw):
    args=canonical(args)
    assert ['python',*args]==shlex.split(spec[key]['cmd'])
    with mu:
        assert all(state[k]['status']=='completed' for k in spec[key]['depends_on']),key
        if state[key]['status']=='completed':return read(X/spec[key]['expected_output'])
        state[key].update(status='running',started=now());persist()
    try:
        info=jobs.task(key,args,**kw)
        verified=verify_result(key)
        with mu:
            state[key].update(status='completed',sha256=verified,end=info['end'],duration=info['duration'],attempt=info['attempt'])
            persist()
        return info
    except Exception:
        with mu:state[key].update(status='stuck',error=traceback.format_exc()[-1200:]);persist()
        raise
def files():
    return {f:sha(X/f) for f in ('aris-manifest.json','aris_queue.py','aris_generate.py','aris_watch.py','aris_summary.py')}
def preflight():
    n=bootstrap()
    for k,v in read(X/'freeze.json')['weights'].items():assert sha(HOME/k)==v,k
    import importlib.metadata as im
    packages={x:im.version(x) for x in ['torch','accelerate','transformers','numpy','scikit-learn','joblib']}
    card=gpu()[0];os.environ['CUDA_VISIBLE_DEVICES']=card['uuid']
    import torch
    a=torch.ones((32,32),dtype=torch.bfloat16,device='cuda')
    assert (a@a).float().mean().item()==32
    env=dict(python=sys.version.split()[0],executable=sys.executable,cuda=torch.version.cuda,packages=packages)
    rec=dict(utc=now(),spec_hash=digest(json.dumps(env,sort_keys=True)),env=env,kernel='BF16 32x32 matmul on '+torch.cuda.get_device_name(0),index=card['index'],ok=True,verified=n,files=files(),freeze=sha(X/'freeze.json'))
    save(Q/'preflight.json',rec)
    ledger=X/'.aris'/'compute';ledger.mkdir(parents=True,exist_ok=True)
    (ledger/'ssh.md').write_text('# ARIS SSH\n\nExisting TYY venv. CUDA kernel and completed outputs verified.\n\n'+json.dumps(rec,indent=2)+'\n')
    (Q/'run_meta.txt').write_text(json.dumps(dict(run_id=manifest['run_id'],upstream=manifest['upstream'],**rec),indent=2)+'\n')
    print(json.dumps(rec))
def pulse():
    while True:
        time.sleep(20)
        try:refresh()
        except Exception:traceback.print_exc()
def main():
    guard=lock('supervisor')
    pre=read(Q/'preflight.json')
    assert pre['ok'] and pre['files']==files() and pre['freeze']==sha(X/'freeze.json')
    n=bootstrap();persist()
    jobs.placement=placement;supervisor.task=dispatch
    (X/'supervisor.pid').write_text(str(os.getpid())+'\n')
    log('aris_start',pid=os.getpid(),completed=n,queue=manifest['run_id'])
    threading.Thread(target=pulse,daemon=True).start()
    try:
        supervisor.stages()
        assert all(r['status']=='completed' for r in state.values())
        persist()
    except Exception:
        trace=traceback.format_exc()
        save(X/f'failure-{time.time_ns()}.json',dict(utc=now(),traceback=trace))
        supervisor.status('failed',traceback=trace)
        raise
if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif sys.argv[1:]==['--run']:main()
    else:raise SystemExit('choose --preflight or --run')
