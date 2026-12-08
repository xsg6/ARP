from common import *
import concurrent.futures,tempfile,time,shutil,sys
from collections import defaultdict,Counter
import numpy as np
from xgboost import XGBClassifier
sys.path.insert(0,str(BASE/'full-analysis-code'))
import full_suite
from ods import flatten_json
verify_frozen();data=rows();split=read(ROOT/'split.json');spec=read(ROOT/'protocol.json')
jar=Path('/home/keyan/TYY/tools/ods-coming/coming-5.2.0-jar-with-dependencies.jar')
expected=read(ROOT/'ods-source-provenance.json');assert sha(jar)==expected['jar_sha256']
assert sha(BASE/'full-analysis-code/ods.py')==expected['adapter_sha256']
assert sha(BASE/'full-analysis-code/full_suite.py')==expected['application_sha256']
root=ROOT/'ods';root.mkdir(exist_ok=True);work=root/'work';work.mkdir(exist_ok=True);logs=root/'candidates';logs.mkdir(exist_ok=True)
groups=defaultdict(list)
for r in data:groups[r['defect']].append(r)
def run_bug(pair):
 bug,rs=pair
 if all((logs/(r['id']+'.json')).exists() for r in rs):return
 sample=read(BASE/'full-suite-combined/candidate-spool'/(rs[0]['id']+'.json'))
 start=time.monotonic()
 with tempfile.TemporaryDirectory(prefix=bug+'-',dir=work) as temp:
  folder=Path(temp);repo=folder/'repo'
  with (root/(bug+'-checkout.log')).open('w') as out:
   checkout=subprocess.Popen(full_suite.checkout_command(sample['executable'],sample,'b',repo),cwd=folder,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
   try:checkout.wait(timeout=300)
   except subprocess.TimeoutExpired:
    import signal
    os.killpg(checkout.pid,signal.SIGKILL);checkout.wait()
  elapsed=time.monotonic()-start
  if checkout.returncode:
   for r in rs:save(logs/(r['id']+'.json'),dict(id=r['id'],supported=False,error='checkout_failed',checkout_seconds=elapsed/len(rs)))
   return
  originals={region['file']:(repo/region['file']).read_bytes() for region in sample['regions']}
  for row in rs:
   destination=logs/(row['id']+'.json')
   if destination.exists():continue
   candidate=read(BASE/'full-suite-combined/candidate-spool'/(row['id']+'.json'));assert candidate['defect']==bug
   begin=time.monotonic();result=dict(id=row['id'],defect=bug,supported=False,checkout_seconds=elapsed/len(rs))
   try:
    changes=full_suite.apply_edits(repo,candidate)
    with tempfile.TemporaryDirectory(dir=work) as tasktemp:
     task=Path(tasktemp);source=task/'input'/'change';source.mkdir(parents=True)
     result['source_hashes']=[]
     for i,(p,before,after) in enumerate(changes):
      pairdir=source/('File'+str(i));pairdir.mkdir()
      for suffix,content in [('s',before),('t',after)]: (pairdir/('change_File'+str(i)+'_'+suffix+'.java')).write_bytes(content)
      result['source_hashes'].append(dict(file=str(p.relative_to(repo)),before=hashlib.sha256(before).hexdigest(),after=hashlib.sha256(after).hexdigest()))
     with (logs/(row['id']+'.log')).open('w') as output:
      command=['java','-Xmx1g','-XX:ActiveProcessorCount=2','-classpath',str(jar),'fr.inria.coming.main.ComingMain','-input','files','-mode','features','-location',str(task/'input'),'-output',str(task/'out')]
      p=subprocess.Popen(command,cwd=task,stdout=output,stderr=subprocess.STDOUT,start_new_session=True)
      try:rc=p.wait(timeout=120)
      except subprocess.TimeoutExpired:
       import signal
       os.killpg(p.pid,signal.SIGKILL);p.wait();raise TimeoutError('Coming feature deadline 120 seconds')
     if rc:raise RuntimeError('Coming exited '+str(rc))
     paths=list((task/'out').glob('features_*.json'));assert len(paths)==1,'Expected one Coming feature document'
     raw=read(paths[0]);features,families=flatten_json(raw);save(logs/(row['id']+'-coming.json'),raw)
     result.update(supported=True,features=features,families=families)
   except Exception as e:result['error']=repr(e)
   finally:
    for rel,content in originals.items():(repo/rel).write_bytes(content)
   result['feature_seconds']=time.monotonic()-begin;save(destination,result)
  print(json.dumps(dict(defect=bug,ods_candidates=len(rs),finished=True)),flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:list(executor.map(run_bug,sorted(groups.items())))
features=[read(logs/(r['id']+'.json')) for r in data]
fit=np.array([r['defect'] in split['fit_defects'] and r['status']=='passed' and r['correct'] in (0,1) and f['supported'] for r,f in zip(data,features)])
valid=np.array([r['defect'] in split['validation_defects'] and r['status']=='passed' and r['correct'] in (0,1) and f['supported'] for r,f in zip(data,features)])
labels=np.array([-1 if r['correct'] is None else r['correct'] for r in data]);assert set(labels[fit])==set(labels[valid])=={0,1}
columns=sorted({k for f,used in zip(features,fit) if used for k in f['features']});assert columns
matrix=np.array([[f.get('features',{}).get(k,0.) for k in columns] for f in features],dtype=np.float32)
allpred=[];configs=[]
for seed in spec['seeds']:
 model=XGBClassifier(objective='binary:logistic',learning_rate=.3,max_depth=6,gamma=.5,n_estimators=300,early_stopping_rounds=20,eval_metric='auc',random_state=seed,n_jobs=2)
 model.fit(matrix[fit],labels[fit],eval_set=[(matrix[valid],labels[valid])],verbose=False)
 index=list(model.classes_).index(1);scores=model.predict_proba(matrix)[:,index];allpred.append(scores)
 params={k:('NaN_missing' if isinstance(v,float) and not np.isfinite(v) else v) for k,v in model.get_params().items()}
 model.save_model(str(root/f'model-{seed}.json'));configs.append(dict(seed=seed,params=params,classes=model.classes_.tolist(),correct_probability_column=index,best_iteration=int(model.best_iteration)))
pred=np.mean(allpred,axis=0)
with (root/'scores.jsonl').open('w') as f:
 for i,r in enumerate(data):f.write(json.dumps(dict(id=r['id'],defect=r['defect'],split=r['split'],score=float(pred[i]),supported=features[i]['supported'],seed_scores=[float(p[i]) for p in allpred]))+'\n')
save(root/'settings.json',dict(completed=True,jar_sha256=sha(jar),columns=columns,feature_column_source='Training candidates only',train_examples=int(fit.sum()),validation_examples=int(valid.sum()),train_labels=dict(Counter(map(int,labels[fit]))),validation_labels=dict(Counter(map(int,labels[valid]))),unsupported=sum(not f['supported'] for f in features),configs=configs,scope='Same-pool retrained Coming JSON feature adapter; external published model not used. Failed candidates retained for deterministic generation-score fallback.'))
