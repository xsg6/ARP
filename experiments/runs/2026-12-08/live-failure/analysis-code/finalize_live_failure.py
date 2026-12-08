"""Integrity and resource-release checks for the completed frozen live round."""
from pathlib import Path
from collections import defaultdict
import datetime,hashlib,importlib.metadata,json,os,platform,signal,subprocess,time,zipfile
import numpy as np

BASE=Path('/home/keyan/TYY/thesis-experiments')
ROOT=BASE/'live-failure-20261208'
def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(n,v):(ROOT/n).write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')
assert read(ROOT/'main-exit.json')['returncode']==0
assert read(ROOT/'complete.json')
report=read(ROOT/'analysis/report.json');audit=read(ROOT/'analysis/feedback-trace-audit.json')
assert report['complete'] and report['completed_jobs']==144
assert audit['source_and_protocol_unchanged'] and audit['input_hashes_unchanged'] and not audit['violations']
assert not audit['live_job_processes'] and audit['work_directory_empty']
protocol=read(ROOT/'protocol.json')
check=dict(online_input=sha(ROOT/'online-input.jsonl')==protocol['online_input_sha256'],
    manifest=sha(BASE/'redesign-20261207/pool-v2/manifest.jsonl')==protocol['frozen_manifest_sha256'],
    buggy_baselines=sha(ROOT/'buggy-baselines.json')==protocol['buggy_baselines_sha256'],
    checkpoints={n:sha(Path(n))==v for n,v in protocol['checkpoints'].items()})
opt=BASE/'optimization-20261207';archive=opt/'publication/development-data.zip'
archive_meta=read(opt/'publication/data-archive.json')
assert sha(archive)==archive_meta['sha256']
scoring={};scoring_hashes={}
with zipfile.ZipFile(archive) as z:
    for n in z.namelist():
        if n.startswith(('hard-negative-scores/hard-fusion5/','hard-negative-scores/hard-last/')) and n.endswith(('.json','.npz')):
            expected=hashlib.sha256(z.read(n)).hexdigest();scoring[str(opt/n)]=sha(opt/n)==expected;scoring_hashes[str(opt/n)]=expected
check.update(scoring_inputs=scoring,scoring_input_expected_sha256=scoring_hashes,scoring_reference_archive_sha256=sha(archive))
assert len(scoring)>=12 and all(scoring.values())
assert check['online_input'] and check['manifest'] and check['buggy_baselines'] and all(check['checkpoints'].values())
rows=[json.loads(s) for s in (ROOT/'online-input.jsonl').read_text().splitlines()]
assert all(not ({'correct','label_basis','status','seconds','passed','compile_seconds','test_seconds','checkout_seconds'}&set(r)) for r in rows)
check.update(passed=True,no_outcomes_or_historical_durations_in_online_input=True)
save('input-integrity-audit.json',check)
jobs=[read(p) for p in (ROOT/'jobs').glob('*.json')]
assert len(jobs)==len({(r['defect'],r['arm'],r['budget']) for r in jobs})==144
assert all(not r['returned_id'] or r['decision_seconds']<=r['budget'] for r in jobs)
assert all(read(ROOT/'cleanup'/(r['key']+'.json'))['status']=='removed' for r in jobs)
repeats=defaultdict(list)
for r in jobs:repeats[r['defect']].append(read(ROOT/'features'/(r['key']+'.json')))
repeat_checks=[]
for defect,fs in repeats.items():
    assert len(fs)==8 and all(f['ok'] and f['ids']==fs[0]['ids'] for f in fs)
    repeat_checks.append(dict(defect=defect,requests=8,max_absolute_score_difference=max(float(np.max(np.abs(np.array(f['p'])-np.array(fs[0]['p'])))) for f in fs)))
save('analysis/final-integrity-audit.json',dict(jobs=144,unique_jobs=True,no_late_return_accepted=True,cleanups_removed=144,
    fresh_score_repeat_checks=repeat_checks,source_checks_passed=True,deadline_overshoots_above_50ms=[{k:r[k] for k in ('key','status','decision_overshoot_seconds')} for r in jobs if r['decision_overshoot_seconds']>.05]))
runtime=dict(captured_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),python=platform.python_version(),platform=platform.platform(),
    packages={n:importlib.metadata.version(n) for n in ('torch','transformers','accelerate','numpy','scipy','scikit-learn','safetensors','tokenizers')},
    java=subprocess.run(['java','-version'],capture_output=True,text=True).stderr,
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,name,driver_version,memory.total','--format=csv,noheader'],text=True),
    workers=8,torch_threads=2,openblas_threads=2,context_tokens=2048,initial_batch_size=1,physical_gpus=[1],
    initial_dtype='Local checkpoint config auto; original dtypes preserved',
    timing_boundary=protocol['boundary'],heldout_status='Development only')
save('runtime-environment.json',runtime)
pid=read(ROOT/'gpu-relaunch.json')['pid'];cmdline=Path(f'/proc/{pid}/cmdline')
def owned_service_alive():
    try:args=cmdline.read_bytes().split(b'\0')
    except FileNotFoundError:return False
    return str(ROOT).encode() in args and any(a.endswith(b'code/live_e2e_features.py') for a in args)
if owned_service_alive():
    os.kill(pid,signal.SIGTERM)
    for _ in range(50):
        if not owned_service_alive():break
        time.sleep(.1)
alive=owned_service_alive()
assert not alive,'Owned GPU feature service did not stop'
save('gpu-service-stop.json',dict(pid=pid,stopped=True,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),physical_gpus=[1],only_verified_owned_process_signaled=True))
save('process-audit.json',dict(live_job_process_groups=audit['live_job_processes'],work_directory_empty=audit['work_directory_empty'],feature_service_stopped=True))
print(json.dumps(dict(integrity_passed=True,scoring_inputs_verified=len(scoring),completed_jobs=144,feature_service_stopped=True,max_fresh_repeat_score_difference=max(r['max_absolute_score_difference'] for r in repeat_checks))))
