"""Read-only intersection of development input controls. No evaluation data."""
import os,sys,hashlib,time,fcntl,json,re,subprocess
from collections import Counter
from pathlib import Path
D=Path(__file__).resolve().parent
P=D/'private-review'
X=D.parent/'expanded-validation-20261214'/'experiment_queue'/'20261214T103102Z'
HIST=D.parent/'budgeted-repair-20261213'/'live'/'historical'/'resident'/'jobs'
E27=D.parent/'dev-screen-20261215'/'e27'/'sealed.json'
OUT=D/'art-join.json'
PIN={'ART_JOIN_PLAN.md':'e1987f84734c143621a7308fcabfd055d505b0c0bb3d3dcd11820bbc1504364c',
     'art-order.local':'bc8003602348e813e7943fd0e92fdf9564e7de138a2d5dcc5f0a376c2253ab30',
     'prompt-verified.json':'03e2b2614f2c596d7148ea4908eea5d8048d5990a0c425593fb95a9292b6ea0b',
     'prompt-seal.json':'10fb2be5ddee006ca8b79315dcba7a0368d023679b4d2f91ef7b7e7ddea54406',
     'prompt-summary.json':'9c22fef3bc18e53885c1cb2a07a889ca52b60b6f680722740ce7c4e50e0c2c3f',
     'method-check.json':'df53c4a5a0a2a6a1047533c6500d14b21ebe4e0156d1389dfdbfebf57b34a03c',
     'art-manifest.json':'93c3fdb7079585b91f405d8ac83cbb91db784011cebb998b5299128b6c1916d8'}
LABELS={'2':'filtered','1':'input_only','0':'not_in_input'}
read=lambda f:json.loads(f.read_bytes())
sha=lambda b:hashlib.sha256(b).hexdigest()
stamp=lambda:time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())

def permitted():
    pressure=float(re.search(r'avg60=([0-9.]+)',Path('/proc/pressure/io').read_text())[1])
    if pressure>8:return 'io'
    if os.getloadavg()[0]>os.cpu_count()*.75:return 'load'
    q=read(X/'queue_state.json')['jobs']
    walls=[q['wall-'+k]['status'] for k in '01']
    if walls==['completed']*2:return ''
    if walls==['pending']*2 and HIST.is_dir() and 0<len(list(HIST.glob('*.json')))<1500:return ''
    return 'original'

def guard():
    while True:
        why=permitted()
        if not why:return
        print(stamp(),'waiting',why,flush=True)
        time.sleep(90)

def pair_count(projects,groups,ready):
    result={}
    for name in ['all',*sorted(set(projects))]:
        item={}
        for code,label in LABELS.items():
            members=[v for p,g,v in zip(projects,groups,ready,strict=True)
                     if (name=='all' or name==p) and g==code]
            item[label]=dict(total=len(members),ready=sum(members),excluded=members.count(False))
        result[name]=item
    return result

def run():
    os.umask(0o077)
    assert os.sched_getaffinity(0)=={35} and os.nice(0)>=19 and os.getenv('CUDA_VISIBLE_DEVICES')==''
    assert 'idle' in subprocess.check_output(['ionice','-p',str(os.getpid())]).decode()
    lock=(P/'art-join.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert not OUT.exists()
    print(stamp(),'start',os.getpid(),flush=True)
    guard()
    assert all(sha((D/k).read_bytes())==v for k,v in PIN.items())
    link=read(D/'art-order.local')
    assert sha(E27.read_bytes())==link['seal']==read(D/'art-manifest.json')['dev_sha256']
    ids=sorted(read(E27)['metadata'])
    groups=link['groups']
    assert len(ids)==len(groups)==70 and sha('\n'.join(ids).encode())==link['order']
    assert Counter(groups)=={'2':21,'1':22,'0':27}
    guard()
    verified=read(D/'prompt-verified.json')
    assert verified['eligible']==verified['ready']==30 and verified['generated']==0
    priors=read(D/'method-check.json')
    digests=read(P/'prompt-digests.json')
    assert set(digests)==set(ids)
    ready=[];projects=[]; reasons={v:Counter() for v in LABELS.values()}
    for i,k in enumerate(ids):
        if i%5==0:guard()
        data=(P/'prompt-inputs'/(k+'.json')).read_bytes()
        assert sha(data)==digests[k]
        item=json.loads(data)
        project=k.partition('-')[0]
        assert item['id']==k and item['project']==project and item['seal']==PIN['prompt-seal.json']
        assert item['reason'] in ('outside_prior_gate','ready')
        good=item['reason']=='ready'
        assert good==(item['previous']=='single_body')
        ready.append(good);projects.append(project)
        reasons[LABELS[groups[i]]][item['previous']]+=1
    assert sum(ready)==30
    matrix=pair_count(projects,groups,ready)
    # Reconcile independently in reverse order using the original method-boundary metadata.
    counter=Counter();audit={}
    for i in reversed(range(len(ids))):
        if i%5==4:guard()
        k=ids[i]
        row=read(P/'checkout'/(k+'.json'))
        assert row['id']==k and row['script']==priors['script']
        valid=row['reason']=='single_body'
        assert valid==ready[i]
        if valid:assert row['context_match']
        p=k.split('-')[0]
        label=LABELS[groups[i]]
        for project in ('all',p):counter[project,label,valid]+=1
        audit.setdefault(label,Counter())[row['reason']]+=1
    assert audit==reasons and sum(audit.values(),Counter())==priors['counts']
    for project,cols in matrix.items():
        for label,v in cols.items():
            assert v['ready']==counter[project,label,True]
            assert v['excluded']==counter[project,label,False]
        if project!='all':
            src=read(D/'prompt-summary.json')['projects'][project]
            assert sum(v['ready'] for v in cols.values())==src['ready']
            assert sum(v['excluded'] for v in cols.values())==src['outside_prior_gate']
    guard()
    out=dict(utc=stamp(),program=sha(Path(__file__).read_bytes()),
             inputs={k:v for k,v in PIN.items() if not k.endswith('.local')},groups=matrix,
             source_reasons=reasons,allocated=len(ids),same_id_only=True,
             checked_on_two_inputs=True,generated=0,new_labels=0,new_independent=0)
    temp=OUT.with_suffix('.part')
    with temp.open('xb') as f:
        f.write((json.dumps(out,sort_keys=True,indent=2)+'\n').encode())
        f.flush();os.fsync(f.fileno())
    os.link(temp,OUT)
    temp.unlink()
    print(stamp(),'complete',sha(OUT.read_bytes()),flush=True)

if __name__=='__main__':
    if not __debug__:raise SystemExit('checks required')
    run()
