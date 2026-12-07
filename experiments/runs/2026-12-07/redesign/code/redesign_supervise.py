"""Record live progress, preserve failure evidence and resume interrupted validation."""
import argparse,collections,datetime,fcntl,hashlib,json,os,shlex,signal,subprocess,time
from pathlib import Path

def now():return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat()
def save(path,value):
    temp=path.with_suffix('.partial');temp.write_text(json.dumps(value,indent=2)+'\n');temp.replace(path)
def tail(path):return path.read_text(errors='replace')[-8000:] if path.exists() else ''
def alive(pid,code):
    try:return str(code).encode() in Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    except FileNotFoundError:return False

def existing(root,code):
    for path in Path('/proc').iterdir():
        if not path.name.isdigit():continue
        try:
            if path.stat().st_uid!=os.getuid():continue
            args=(path/'cmdline').read_bytes().split(b'\0')
            if str(code).encode() in args and str(root/'live-60s').encode() in args:return int(path.name)
        except (FileNotFoundError,ProcessLookupError,PermissionError):continue
    return None

def snapshot(root):
    live=root/'live-60s';rows=[json.loads(p.read_text()) for p in (live/'jobs').glob('*.json')]
    by_arm=collections.defaultdict(collections.Counter)
    for row in rows:
        count=by_arm[row['arm']];count['completed']+=1;count['returned']+=bool(row['returned_id'])
        count['attempts']+=len(row['attempts']);count['deadline_overshoots']+=row['overshoot_seconds']>0
    return dict(observed=now(),live_completed=len(rows),live_expected=788,live_by_arm=dict(by_arm),
        phases={name:(root/path).exists() for name,path in {
            'features':'features-batched.npz.json','scores':'scores/complete.json','replay':'replay/settings.json',
            'injection_generation':'residual-injection/complete.json','injection_validation':'residual-validation/complete.json',
            'live':'live-60s/complete.json','audit':'audit.json'}.items()})

def abandoned_children(root):
    # Only session groups explicitly tied to this run's private validation workspaces.
    prefix=str(root/'live-60s/work')+'/'
    output=subprocess.check_output(['ps','-u',str(os.getuid()),'-o','pid=,pgid=,args='],text=True)
    selected=[]
    for line in output.splitlines():
        pid,group,args=line.strip().split(None,2)
        if prefix in args and int(group)!=os.getpgrp():selected.append((int(pid),int(group)))
    groups={group for _,group in selected}
    for group in groups:
        try:os.killpg(group,signal.SIGTERM)
        except ProcessLookupError:pass
    if groups:time.sleep(2)
    for group in groups:
        try:os.killpg(group,signal.SIGKILL)
        except ProcessLookupError:pass
    return selected

def finish(root):
    report=snapshot(root)
    assert report['live_completed']==788 and all(r['completed']==197 for r in report['live_by_arm'].values())
    for key,path in {'live':'live-60s/summary.json','replay_settings':'replay/settings.json',
                     'injection':'residual-validation/summary.json','injection_selection':'residual-injection/selection.json',
                     'audit':'audit.json'}.items():
        report[key]=json.loads((root/path).read_text())
    report['interpretation']=['Selected beta is zero; joint and ratio share the same policy. Live differences measure repeated-runtime variability.',
        'Unknown correctness is reported as lower and upper bounds.',
        'New results on previously inspected test projects remain exploratory.',
        'Historical-cost replay, live precomputed-score validation and four-case injection diagnostics have distinct scopes.']
    save(root/'final-summary.json',report)
    rows=[json.loads(p.read_text()) for p in sorted((root/'live-60s/jobs').glob('*.json'))]
    (root/'live-outcomes.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    save(root/'ready-for-github-sync.json',dict(created=now(),files=['final-summary.json','live-outcomes.jsonl','live-60s/summary.json','live-60s/complete.json']))

def run(args):
    root=args.root;code=root/'code/redesign_live.py';pid=args.pid;retries=0;child=None
    with (root/'supervisor.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            state=snapshot(root);state.update(supervised_pid=pid,restarts=retries,worker_alive=alive(pid,code))
            save(root/'progress.json',state)
            if state['phases']['live']:
                finish(root);print('Completed and summarized',now(),flush=True);return
            if not state['worker_alive']:
                running=existing(root,code)
                if running is not None:
                    pid=running;continue
                diagnostic=dict(observed=now(),pid=pid,known_exit_code=child.poll() if child else None,
                    log_tail=tail(root/'live-60s.log'),memory=Path('/proc/meminfo').read_text(),
                    cause='See captured traceback when available; otherwise external termination cause is unresolved')
                save(root/f'interruption-{retries:02}.json',diagnostic)
                if retries>=args.retries:
                    save(root/'recovery-needs-attention.json',diagnostic);return
                diagnostic['terminated_abandoned_children']=abandoned_children(root)
                save(root/f'interruption-{retries:02}.json',diagnostic)
                expected=json.loads((root/'live-60s/settings.json').read_text())['code_sha256']
                actual=hashlib.file_digest(code.open('rb'),'sha256').hexdigest()
                if actual!=expected:raise RuntimeError('Resume code differs from frozen live settings')
                command=['/home/keyan/TYY/.venv/bin/python','-u',str(code),str(root.parent/'full-suite-combined'),
                         str(root/'pool-v2'),str(root/'replay'),str(root/'live-60s'),'--workers','8','--budget','60']
                shell='source /home/keyan/TYY/env.sh; export PYTHONPATH='+shlex.quote(str(root/'code')+':'+str(root.parent/'full-analysis-code'))
                shell+='; export OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2; exec '+shlex.join(command)
                child=subprocess.Popen(['bash','-c',shell],stdout=(root/'live-60s.log').open('ab'),stderr=subprocess.STDOUT,start_new_session=True)
                pid=child.pid;retries+=1;print('Resumed live validation',pid,now(),flush=True)
            time.sleep(30)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--pid',type=int,required=True)
    p.add_argument('--retries',type=int,default=3);run(p.parse_args())
