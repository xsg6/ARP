from common import *
import concurrent.futures,fcntl,signal,sys,threading,time,traceback,zipfile
PY='/home/keyan/TYY/.venv/bin/python'
def state(phase,**kw):save(ROOT/'pipeline-status.json',dict(phase=phase,pid=os.getpid(),utc=utc(),**kw))
def stage(name,command,hours=24):
 if (ROOT/'logs'/(name+'-exit.json')).exists() and read(ROOT/'logs'/(name+'-exit.json'))['returncode']==0:return
 start=time.monotonic()
 with (ROOT/'logs'/(name+'.log')).open('ab') as out:
  p=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
  save(ROOT/'logs'/(name+'-launch.json'),dict(pid=p.pid,utc=utc(),command=command))
  try:rc=p.wait(timeout=hours*3600)
  except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait();rc=124
 save(ROOT/'logs'/(name+'-exit.json'),dict(returncode=rc,seconds=time.monotonic()-start,utc=utc()))
 if rc:raise RuntimeError(name+' failed; see logs/'+name+'.log')
def archive():
 files=[p for p in ROOT.rglob('*') if p.is_file() and '__pycache__' not in p.parts and 'publication' not in p.parts and p.suffix not in ['.partial','.lock','.pt','.npz'] and p.name!='manifest.jsonl']
 inventory_files=[dict(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p)) for p in files]
 pub=ROOT/'publication';save(pub/'artifact-manifest.json',inventory_files)
 with zipfile.ZipFile(pub/'chapter3-results.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for p in files:z.write(p,str(p.relative_to(ROOT)))
  z.write(pub/'artifact-manifest.json','artifact-manifest.json')
 with zipfile.ZipFile(pub/'chapter3-results.zip') as z:assert z.testzip() is None
 save(pub/'archive.json',dict(path='chapter3-results.zip',sha256=sha(pub/'chapter3-results.zip'),files=len(files)+1,scope='Reports, per-candidate scores, per-seed raw predictions, timings, code and source provenance. Tensor caches and trained heads remain on the server.'))
def main():
 lock=(ROOT/'pipeline.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 verify_frozen();assert read(ROOT/'implementation-check.json')['passed'];assert read(ROOT/'github-preregistration.json')['commit']
 try:
  state('base_cache_ablation_and_model_download',planned_heads=105)
  with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
   download=ex.submit(stage,'downloads',[PY,'download_models.py'],24)
   base=ex.submit(stage,'base-training',[PY,'train_compare.py','--feature-set','base'],12)
   ods=ex.submit(stage,'ods',[PY,'ods_supplement.py'],72)
   base.result();download.result()
   state('fresh_instruct_and_deepseek_features')
   stage('features',[PY,'extract_features.py'],48)
   state('instruct_ablation')
   stage('instruct-training',[PY,'train_compare.py','--feature-set','instruct'],12)
   state('deepseek_equal_width_comparison')
   stage('deepseek-training',[PY,'train_compare.py','--feature-set','deepseek'],6)
   state('waiting_for_ods',core_neural_heads_complete=True)
   ods.result()
  stage('evaluation',[PY,'evaluate_extras.py'],2)
  state('core_supplements_complete',not_started=['native_InCoder_entropy','PRISM','PrevaRank','real_cold_wallclock_budget_validation'],result_sync='pending_next_chat_check')
  archive()
 except Exception:
  error=traceback.format_exc();(ROOT/'pipeline-error.log').write_text(error);state('failed',error=error,completed_stages_retained=True);raise
if __name__=='__main__':main()
