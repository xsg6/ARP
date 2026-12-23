"""E32. Immutable, read-only inputs. No prior validation files or labels."""
from pathlib import Path
from collections import Counter
import sys,os,math,json,hashlib,re,traceback,time,shutil
if not __debug__:raise SystemExit('assertions required')
D=Path(__file__).resolve().parent
R=D.parent
X=R.parent/'expanded-validation-20261214'
Q=X/'experiment_queue'/'20261214T103102Z'
B=R.parent/'budgeted-repair-20261213'
J=D/'jobs'
TMP=D/'scratch'
RUN='run_20261223_32c74bd1'
G={'qwen':'Qwen2.5-Coder-7B-Instruct','deepseek':'deepseek-coder-6.7b-instruct'}
A=['B0','B3','M0','M3']
PINS={'PLAN.md':'33bc63f48fd582ad4b435237a6c2ce2d8b0d2502a00550f1fbd2a375b5787457',
'roster.json':'8e3a297201ca0bc4b28df12132bafac4b93bc64085ea0f3425ea2adb6bc722ea',
'../e27/trial.py':'03d8b42e00998eecfdc6e0b042f033e4561dcccfefb3e145c886a9a763ed6fa5',
'../e27/check.py':'ea5fd758ec408de84e1a87f5b51327b1eacd6867d4ffaca1d38b9d2ece791362',
'../e7/syntax.py':'f696c41c65dc95c3c6b8eee9a7d6803d368c2fbf0a59f3e2720a8dd8bba0c261',
'../e6/prepare.py':'0668f26d2e66a80bec6d2d29fc8cf8931233c139118926082aef9b0ff8ddd874',
'../e2/risk.py':'7fcf36e93450a044418219499e2d5666d6806362c0af1b33a8062be05b6c1433'}
UP={'subjects.jsonl':'f31c2dd59a81da3f8758b5a73aab5ddfbf850c4bafbc5fdcb9d5d7109e60e035',
'blocks.json':'2846c60facc26c5c8fe8fa26e6ed4d6aad05c1a09eecd1b139b70c38218613e1',
'protocol.json':'bdd0a102ee8d8f4c4d179938d8f4c869aa493c8782e1bdb45285c5183f221d15',
'freeze.json':'0c0f75da8090dd823d74b301ada56ef6b43b90b76f308c0233dc061591725f62',
'registration.json':'28eff267538c00b78b7da6932ba9bb1207e3a30d1ff1071be51f59eb484a0f15'}
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def pin():
    for name,h in PINS.items():assert sha(D/name)==h,name
    for name,h in UP.items():assert sha(X/name)==h,name
pin()
sys.path.insert(0,str(R/'e27'))
import trial as T
assert T.D==R/'e27'
sys.path[:0]=[str(D),str(R/'e27')]
if __name__=='__main__':sys.modules['run']=sys.modules[__name__]
S=T.S
S.SCRATCH=T.TMP=TMP
save=T.save
stamp=T.stamp
def schedule(i):
    return [A[(i+k)%4] for k in (0,1,3,2)]
def state():
    return read(Q/'queue_state.json')
def complete():
    return state()['counts']=={'completed':630} and read(Q/'progress.json')['completed'] is True
def permits():
    w=state()
    if all(w['jobs']['wall-'+i]['status']=='completed' for i in ('0','1')):return True
    if any(w['jobs']['wall-'+i]['status']!='pending' for i in ('0','1')):return False
    k=read(B/'status.json')
    n=sum(1 for p in (B/'live/historical/resident/jobs').glob('*.json'))
    return k['stage']=='live-historical-resident' and k['phase']=='running' and 0<n<1500 and Path('/proc',str(k['pid'])).exists()
def table():
    roster=read(D/'roster.json')
    subjects=[json.loads(v) for v in (X/'subjects.jsonl').read_bytes().splitlines()]
    blocks=read(X/'blocks.json')
    assert len(subjects)==len(set(x['id'] for x in subjects))==444
    for phase,group in roster.items():
        assert sorted((r['id'] for r in subjects if r['phase']==phase),key=lambda n:hashlib.sha256(('E32|'+n).encode()).digest())==group
    assert [len(roster[p]) for p in ('independent','seen_project')]==[323,43]
    bugs={b for v in roster.values() for b in v}
    assert len(bugs)==366
    idx={b:j for j,bs in enumerate(blocks) for b in bs if b in bugs}
    assert set(idx)==bugs and all(set(blocks[j])<=bugs for j in idx.values())
    assert sum(len(blocks[j]) for j in set(idx.values()))==366
    return roster,idx
def source(bug):
    proj,num=bug.split('-')
    assert re.fullmatch('[A-Za-z]+-[0-9]+',bug)
    f=S.TOOLS/'projects'/proj/'trigger_tests'/num
    if not f.is_file():return [],None
    txt=f.read_text(encoding='utf8',errors='replace')
    names=sorted(set(re.findall(r'^--- ([A-Za-z0-9_.$]+::[A-Za-z0-9_$]+)\s*$',txt,re.M)))
    if set(names)!=set(re.findall(r'^--- (.+)$',txt,re.M)):names=[]
    return names[:1],sha(f)
def setup():
    pin()
    assert os.nice(0)>=15 and os.sched_getaffinity(0)=={34} and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert sha(S.exe)=='651c16f5c1d3c9bea4f58ef1f6447c02cef3da876bcb2ad8e1fe46a4047d2eeb'
    assert sha(S.TOOLS/'bin/d4j/d4j-test')=='14831ed8e63844b8101d38382e033d72633c8c1bc088344e1837c9298f287333'
    S.check(R/'e7/bin',read(R/'e7/lock.json')['binaries'])
    assert sha(Path(S.F.__file__))==read(R/'e6/lock.json')['evaluator']
    roster,idx=table()
    jobs=state()['jobs'];pred={};dig=hashlib.sha256()
    def grab(path):
        assert path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(X.resolve())
        buf=path.read_bytes()
        dig.update(hashlib.sha256(buf).digest())
        return json.loads(buf)
    for gi,(g,name) in enumerate(G.items()):
        for j in sorted(set(idx.values())):
            f=X/'pools'/name/'predictions'/f'{j}.jsonl'
            record=jobs[f'predict-{gi}-{j}']
            buf=f.read_bytes()
            assert record['status']=='completed' and hashlib.sha256(buf).hexdigest()==record['sha256']
            dig.update(hashlib.sha256(buf).digest())
            for y in map(json.loads,buf.splitlines()):
                if y['arm'] not in ('light','multi'):continue
                key=(g,y['defect'],y['arm'])
                assert idx[y['defect']]==j and key not in pred
                pred[key]=y
    assert len(pred)==366*4
    off=Counter();meta={};plan=[];empty=[];data=[];coverage={}
    for phase,bugs in roster.items():
        for bi,bug in enumerate(bugs):
            project,num=bug.split('-')
            ts,h=source(bug)
            elig=grab(X/'admission'/(bug+'.json'))['eligible']
            meta[bug]=dict(phase=phase,eligible=elig,triggers=len(ts),trigger_sha=h)
            c=None
            for g in list(G)[::(-1 if bi%2 else 1)]:
                root=X/'pools'/G[g]
                a=grab(root/'generation'/(bug+'.json'))
                assert (a['defect'],a['model'],a['phase'])==(bug,G[g],phase)
                ids=sorted(a['ids']);n=len(ids)
                assert n==a['unique']==len(set(ids))
                assert (a['status']=='ineligible')==(not elig)
                assert (a['status'],a['draws']) in [('ineligible',0),('prompt_too_long',0),('generated',50)]
                assert n<=a['draws'] and (a['status']!='prompt_too_long' or a['tokens']>4096)
                orders={};fee={}
                for k in ['light','multi']:
                    r=pred[g,bug,k];scores=r['audit']['scores']
                    assert sorted(scores)==ids and r['order']==sorted(ids,key=lambda i:(-scores[i],i))
                    orders[k]=[ids.index(i) for i in r['order']]
                    fee[k]=r['resident']
                    assert math.isfinite(fee[k]) and fee[k]>=0
                info=coverage.setdefault(g,{})[bug]=dict(n=n,status=a['status'],draws=a['draws'],parsed=0)
                if not n:
                    empty.append([bug,g])
                    continue
                if c is None:
                    c=grab(X/'roster-data/roster'/(bug+'.json'))
                    assert c['id']==c['project']+'-'+c['bug']==bug and c['harness']=='2.0.1/java8'
                    assert c['phase']==phase and Path(shutil.which(c['executable'],path=S.F.ENV['PATH'])).resolve()==S.exe.resolve()
                items=[];seen=set()
                for cid in ids:
                    assert re.fullmatch('[0-9a-f]+',cid)
                    v=grab(root/'spool'/(cid+'.json'))
                    assert v['defect']==bug and v['id']==cid and v['regions']==c['regions']
                    assert S.F.digest(json.dumps([bug,v['replacements']],ensure_ascii=True))==cid
                    assert len(v['replacements'])==len(v['regions'])>0
                    assert all(not Path(x['file']).is_absolute() and '..' not in Path(x['file']).parts for x in v['regions'])
                    for q in v['source_draws']:
                        assert q not in seen and 0<=q<50
                        seen.add(q)
                    items.append(dict(regions=v['regions'],replacements=v['replacements']))
                info['parsed']=len(seen)
                assert n<=len(seen)<=50
                arms=schedule(off[g,project]);off[g,project]+=1
                plan.append(dict(index=len(plan),bug=bug,phase=phase,gen=g,n=n,orders=orders,fee=fee,arms=arms))
                data.append((c,items,ts))
    assert len(meta)==366 and len(plan)==659 and len(empty)==73
    assert sum(b['n'] for b in plan)==13516
    assert {(p,g):sum(b['n'] for b in plan if b['phase']==p and b['gen']==g) for p in roster for g in G}=={
        ('independent','qwen'):7014,('independent','deepseek'):5158,('seen_project','qwen'):851,('seen_project','deepseek'):493}
    obj=dict(run=RUN,metadata=meta,plan=plan,empty=empty,coverage=coverage,private_inputs_sha256=dig.hexdigest(),
             pins=PINS,upstream=UP,program={k:sha(D/k) for k in ('run.py','report.py','smoke.py','launch.sh')},gpu=False)
    return data,obj
def sequence(w):
    for b in w['plan']:
        for pos,m in enumerate(b['arms']):
            yield f"{b['index']:03d}_{m}",dict(run=RUN,index=b['index'],arm=m,order=pos,bug=b['bug'],gen=b['gen'])
def inspect(w):
    found={p.name for p in J.glob('*.json')}
    seq=list(sequence(w))
    assert found=={k+'.json' for k,_ in seq[:len(found)]}
    for key,ident in seq[:len(found)]:
        p=J/(key+'.json');x=read(p)
        assert not p.is_symlink() and all(x[k]==v for k,v in ident.items())
        order=w['plan'][x['index']]['orders'][T.rank(x['arm'])]
        assert [v['i'] for v in x['rows']]==order
        assert 0<x['rows'][-1]['finish_ns']<=x['wall_ns'] and x['finished']
    return len(found)
def event(z,err,frames):
    folder=D/'incidents';folder.mkdir(mode=0o700,exist_ok=True)
    assert folder.resolve()==folder
    if not any(read(p)['session']==z['session'] and read(p)['key']==z['key'] for p in folder.glob('*.json')):
        save(folder/(z['key']+'_'+str(time.time_ns())+'.json'),dict(z,error=err,frames=frames,logged=stamp()))
def main(mode):
    if (D/'finished.json').exists():raise RuntimeError('already finished')
    for p in (TMP,J):
        p.mkdir(mode=0o700,exist_ok=True)
        assert p.resolve()==p
    progress=D/'progress.json'
    if progress.exists():
        z=read(progress)
        if z['phase']=='running' and not (J/(z['key']+'.json')).exists():event(z,'UncommittedArm',[])
    for p in (D/'incidents').glob('*.json'):
        assert p.with_suffix('.reviewed').is_file() and p.with_suffix('.reviewed').read_text().strip()==sha(p),'incident review required'
    assert not any(TMP.iterdir())
    data,w=setup()
    if mode=='prepare':
        assert not progress.exists() and not (D/'sealed.json').exists() and not list(J.iterdir())
        S.sanity()
        import smoke
        assert Path(smoke.__file__).resolve()==D/'smoke.py'
        tests=smoke.check()
        save(D/'preflight.json',dict(ok=True,utc=stamp(),test=tests,project_scope=len(w['metadata']),slots=len(data),tasks=len(data)*4,
          core=list(os.sched_getaffinity(0)),nice=os.nice(0),python=sys.version.split()[0],gpu=False))
        w['preflight']=sha(D/'preflight.json')
        save(D/'sealed.json',w);assert read(D/'sealed.json')==w
        print('READY',RUN,len(data),sha(D/'sealed.json'),stamp());return
    w['preflight']=sha(D/'preflight.json')
    assert w==read(D/'sealed.json') and read(D/'preflight.json')['ok']
    done=inspect(w)
    if mode=='verify':
        print('VERIFIED',done,sha(D/'sealed.json'));return
    assert mode=='run'
    session=stamp();print('SESSION',session,'prior',done,'cpu',sorted(os.sched_getaffinity(0)),'nice',os.nice(0),'gpu off')
    for key,ident in list(sequence(w))[done:]:
        i=ident['index'];b=w['plan'][i];m=ident['arm']
        if not permits():
            print('WAIT_ORIGINAL',key,stamp())
            while not permits():
                save(progress,dict(session=session,phase='waiting_original',key=key,utc=stamp()),True)
                time.sleep(180)
            # A pause between paired arms is not a continuous measurement.
            session=stamp()
            print('RESUMED',key,session)
        z=dict(session=session,phase='running',key=key,utc=stamp())
        save(progress,z,True);print('START',key,z['utc'])
        try:
            row=T.measure(b,data[i],m)
            assert [x['i'] for x in row['rows']]==b['orders'][T.rank(m)]
            save(J/(key+'.json'),dict(**ident,session=session,**row))
        except BaseException as ex:
            event(z,type(ex).__name__,[[Path(a.filename).name,a.lineno,a.name] for a in traceback.extract_tb(ex.__traceback__)])
            raise
        print('DONE',key,stamp())
    assert inspect(w)==2636 and not any(TMP.iterdir())
    files={p.name:sha(p) for p in sorted(J.glob('*.json'))}
    save(D/'finished.json',dict(run=RUN,finished=stamp(),jobs=files,seal=sha(D/'sealed.json'),
                              metadata={k:source(k)[1] for k in w['metadata']}))
    save(progress,dict(session=session,phase='measured',utc=stamp()),True)
if __name__=='__main__':
    try:
        assert sys.argv[1:] in (['prepare'],['run'],['verify'])
        main(sys.argv[1])
    except Exception as ex:
        print('ERROR',stamp(),type(ex).__name__,[(Path(a.filename).name,a.lineno,a.name) for a in traceback.extract_tb(ex.__traceback__)])
        sys.exit(1)
