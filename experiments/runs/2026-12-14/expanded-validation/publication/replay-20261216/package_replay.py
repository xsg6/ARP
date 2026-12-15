"""Read-only checks of closed stage records. Save a code-free replay snapshot, never run jobs."""
from pathlib import Path
from collections import Counter
from zipfile import ZipFile,ZIP_DEFLATED
import os,json,sys,math,re,hashlib,datetime,io
D=Path(__file__).resolve().parent
x=D.parent.parent
q=x/'experiment_queue'/'20261214T103102Z'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def rows(p):return [json.loads(t) for t in p.read_bytes().splitlines() if t]
def dump(x):return (json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))+'\n').encode()
def safe(data):
    assert not re.search(rb'/home/|[A-Z]:\\|BEGIN [A-Z ]*PRIVATE KEY|Authorization:|api[_-]?key|ssh-rsa|https?://[0-9]|(?:\d{1,3}\.){3}\d{1,3}:\d+',data,re.I)
def output(file,data):
    p=D/file
    if p.exists():assert p.read_bytes()==data
    else:
        with p.open('xb') as f:f.write(data)
def main():
    assert __debug__ and os.getpriority(os.PRIO_PROCESS,0)>=15
    if (D/'audit.json').exists():print('snapshot already exists');return
    state=read(q/'queue_state.json');jobs=state['jobs'];pr=read(q/'progress.json')
    nonwall={k for k in jobs if not k.startswith('wall-')}
    assert len(jobs)==630 and len(nonwall)==628
    if not (len([k for k in nonwall if jobs[k]['status']=='completed'])==628 and pr['replay_ready']
            and (x/'replay-complete.json').exists() and (q/'report.md').is_file() and (q/'independent-summary.json').is_file()):
        print('pending formal snapshot');return
    assert not pr['completed'] and sum(k.startswith('wall-') and v['status']=='completed' for k,v in jobs.items())==0
    manifest=read(x/'aris-manifest.json')
    assert sha(q/'manifest.json')==sha(x/'aris-manifest.json')
    assert {a['name'] for a in manifest['phases']}==set(jobs)
    reg=read(x/'registration.json')
    assert reg['commit']==manifest['frozen_commit']==read(x/'empty-recovery.json')['frozen_commit']
    assert reg['freeze_sha256']==sha(x/'freeze.json')==read(q/'preflight.json')['freeze']
    frozen=read(x/'freeze.json')['files']
    for rel,h in frozen.items():
        target=x.parent.parent/rel
        assert rel.startswith(('thesis-experiments/','models/','tools/'))
        assert target.resolve().is_relative_to(x.parent.parent.resolve()) and sha(target)==h,rel
    for rel,h in (read(x/'empty-recovery.json')['patch']|read(q/'preflight.json')['files']).items():
        assert sha(x/rel)==h
    assert read(x/'empty-regression.json')['passed'] and read(x/'smoke-result.json')['ok']
    assert read(x/'controls-status.json')['completed']==444
    blocks=read(x/'blocks.json');ids={r['id']:r['phase'] for r in rows(x/'subjects.jsonl')}
    assert len(blocks)==77 and sorted(sum(blocks,[]))==sorted(ids)
    assert Counter(ids.values())==dict(independent=323,development=78,seen_project=43)
    names=read(x/'protocol.json')['generation']['names']
    assert len(names)==2 and set(names)==set(pr['pools'])
    logged={};scripts={};byop=Counter()
    for k in sorted(nonwall):
        j=jobs[k];assert j['expected_output']==f'logs/{k}.done.json'
        m=read(x/j['expected_output'])
        assert m['job']==k and m['rc']==0
        a=m['args'];op=k.split('-')[0];name=a[1];root=x/'pools'/name
        scripts[a[0]]=sha(x/a[0]);byop[op]+=1
        if op=='report':actual=sha(x/'results'/a[2]/name/a[3]/'metrics.json')
        elif op=='generate':
            actual=hashlib.sha256(''.join(sha(root/'generation'/(b+'.json')) for b in blocks[int(a[2])]).encode()).hexdigest()
        else:actual=sha(root/({'predict':'predictions','validate':'validated','evidence':'supplement'}[op])/(a[2]+'.jsonl'))
        assert actual==j['sha256']
        logged[k]={f:j[f] for f in ['sha256','end','duration','attempt']}
        logged[k]['script']=a[0]
    assert byop==dict(generate=154,validate=154,predict=154,evidence=154,report=12)
    complete=read(x/'replay-complete.json')
    assert complete['blocks']==77 and complete['models']==names
    summary=read(q/'independent-summary.json')
    assert all('cold' not in entry for entry in summary.values())
    textfiles={'report.md':(q/'report.md').read_bytes(),'independent-summary.json':(q/'independent-summary.json').read_bytes()}
    content={}
    for f in ('registration.json','protocol.json','blocks.json','timing-cohort.json','replay-complete.json','controls-status.json'):
        content['config/'+f]=(x/f).read_bytes()
    content['config/partitions.json']=dump(ids)
    content['checks/jobs.json']=dump(logged)
    content['checks/progress.json']=dump({k:pr[k] for k in ('utc','queue_counts','pools','totals','eligible','prior_serial','budget_serial','replay_ready','completed')})
    events=rows(x/'events.jsonl')
    eventset={'task_error','task_done','task_start','aris_driver_exit','aris_handoff','aris_driver','aris_start'}
    ed=[{k:e[k] for k in ['utc','what','job','attempt','rc','retry','duration','gpu'] if k in e} for e in events if e['what'] in eventset]
    content['checks/execution.jsonl']=b''.join(map(dump,ed))
    for f in ['watch.log','driver.log']:
        logrows=[]
        for line in (q/f).read_bytes().splitlines():
            try:r=json.loads(line)
            except ValueError:continue
            if isinstance(r,dict) and r.get('what') in eventset:
                logrows.append({k:r[k] for k in ['utc','what','job','attempt','rc','retry','duration','gpu'] if k in r})
        content['checks/'+f+'.jsonl']=b''.join(map(dump,logrows))
    releases={}
    for phase,n in Counter(ids.values()).items():
        expected={bug for bug in ids if ids[bug]==phase}
        for tag in names:
            counts=pr['pools'][tag]['cohorts'][phase]
            assert counts['assigned']==counts['closed']==counts['validation_closed']==n
            for kind in ['validated','supplement']:
                key=f'{phase}/{tag}/{kind}';folder=x/'results'/key
                ov=read(folder/'overlap.json')
                assert ov['count']==len(set(ov['ids']))
                content[key+'/overlap.json']=(folder/'overlap.json').read_bytes()
                for extra in (['','/excluding_seen_windows'] if ov['count'] else ['']):
                    name=key+extra;d=x/'results'/name;stats=read(d/'metrics.json')
                    assert n==stats['defects'] and len(stats['metrics'])==11
                    assert stats['n']==counts['validated_candidates']-(ov['count'] if extra else 0)
                    if not extra:
                        assert stats['candidate_statuses']==counts['statuses']
                        if kind=='validated':assert stats['positives']==counts['reference_matches']
                    if not extra and phase=='independent':
                        s=summary[tag][kind]
                        assert s['overlap']==ov['count'] and all(s[k]==stats[k] for k in s if k!='overlap')
                    details=rows(d/'by-defect.jsonl')
                    allow=set('defect arm n correct_ranks rr top1 top5 calls estimated_resident_score_seconds resident180 resident600 resident1800 validation_only180 validation_only600 validation_only1800 unknown_seen attempts'.split())
                    assert len(details)==n*11 and all(set(r)==allow for r in details)
                    assert len({(r['defect'],r['arm']) for r in details})==n*11 and {r['defect'] for r in details}==expected
                    content[name+'/metrics.json']=(d/'metrics.json').read_bytes()
                    content[name+'/by-defect.jsonl']=(d/'by-defect.jsonl').read_bytes()
                    releases[name]=dict(rows=len(details),n=stats['n'],known_repairable=stats['known_repairable'])
    for k,b in (textfiles|content).items():safe(b)
    checks={k:hashlib.sha256(b).hexdigest() for k,b in (textfiles|content).items()}
    z=io.BytesIO()
    with ZipFile(z,'w',compression=ZIP_DEFLATED,compresslevel=9) as arc:
        for k,b in sorted(content.items()):arc.writestr(k,b)
    data=z.getvalue()
    audit=dict(stage='offline_replay',queue_id=state['run_id'],frozen_commit=reg['commit'],queue_counts=pr['queue_counts'],
        snapshot=pr['utc'],live_complete=False,phase_counts=byop,files=checks,models=names,groups=releases,
        freeze_files_verified=len(frozen),checksums_checked=len(logged),scripts=scripts,
        queue_code=read(q/'preflight.json')['files'],compatibility=read(x/'empty-recovery.json')['patch'],
        tasks_retried=[k for k,j in logged.items() if j['attempt']],errors_seen=sum(e['what']=='task_error' for e in ed),
        after_handoff_errors=sum(e['what']=='task_error' and e['utc']>read(q/'handoff.json')['utc'] for e in ed),
        archive_sha256=hashlib.sha256(data).hexdigest(),packaging=sha(Path(__file__)))
    safe(dump(audit))
    for f,b in textfiles.items():output(f,b)
    output('replay.zip',data);output('audit.json',dump(audit))
    print('OK',len(releases),len(data),audit['archive_sha256'])
if __name__=='__main__':main()
