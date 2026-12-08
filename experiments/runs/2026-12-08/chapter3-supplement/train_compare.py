from common import *
import argparse,time
from types import SimpleNamespace
from collections import defaultdict
ap=argparse.ArgumentParser();ap.add_argument('--feature-set',choices=['base','instruct','deepseek'],required=True);args=ap.parse_args()
verify_frozen();gpu=select_training_gpu()
import numpy as np,pandas as pd,torch
from scipy.special import expit
from sklearn.metrics import roc_auc_score
from scorer import train_head,Scorer
torch.set_num_threads(2);torch.set_num_interop_threads(2)
spec=read(ROOT/'protocol.json');split=read(ROOT/'split.json');data=rows();frame=pd.DataFrame(data)
frame['group']=frame['defect'];frame['correct']=frame.correct.fillna(-1).astype(int)
out=ROOT/'results'/args.feature_set;out.mkdir(exist_ok=True)
cache=np.load(spec['cache'],allow_pickle=False);assert cache['ids'].tolist()==frame.id.tolist()
x=cache['diff'];dims=list(map(int,cache['widths']))
if args.feature_set=='base':h=cache['prefix'];valid=np.ones(len(data),bool)
else:
 name='instruct' if args.feature_set=='instruct' else 'deepseek'
 c=np.load(ROOT/'features'/(name+'.npz'),allow_pickle=False);assert c['ids'].tolist()==frame.id.tolist();h=c['prefix'];dims=list(map(int,c['widths']));valid=c['valid'];c.close()
cache.close()
fit=frame.defect.isin(split['fit_defects']).to_numpy() & frame.status.eq('passed').to_numpy() & frame.correct.ge(0).to_numpy()
val=frame.defect.isin(split['validation_defects']).to_numpy() & frame.status.eq('passed').to_numpy() & frame.correct.ge(0).to_numpy()
training_support=valid if args.feature_set=='base' else np.load(ROOT/'features/common-training-support.npy')
fit &= training_support;val &= training_support
assert set(frame.correct[fit])==set(frame.correct[val])=={0,1}
targets=np.flatnonzero(frame.split.eq('test'));held=np.flatnonzero(frame.defect.isin(split['validation_defects']))
ids=frame.id.tolist();labels=frame.correct.to_numpy();groups=defaultdict(list)
for i,r in enumerate(data):groups[r['defect']].append(i)
save(out/'runtime.json',dict(gpu=gpu,utc=utc(),features=args.feature_set,fit=int(fit.sum()),validation=int(val.sum()),known_label_training_only=True,cache_sha256=sha(spec['cache']) if args.feature_set=='base' else None))
variants=spec['variants'] if args.feature_set!='deepseek' else ['equal_edit_large']
def project(array,width,seed):
 rng=np.random.default_rng(seed);matrix=(rng.standard_normal((array.shape[-1],width))/np.sqrt(width)).astype(np.float32)
 return array@matrix
projected=None;summary=[];bydefect={}
def evaluate(pred,indices):
 chosen=set(map(int,indices));records=[]
 for bug,ix in sorted(groups.items()):
  ix=[i for i in ix if i in chosen]
  if not ix:continue
  ordered=sorted(ix,key=lambda i:(not valid[i],-float(pred[i]) if valid[i] else -float(data[i].get('gen_score',-1e9)),ids[i]))
  rank=next((j+1 for j,i in enumerate(ordered) if labels[i]==1),None)
  records.append(dict(defect=bug,project=data[ix[0]]['project'],candidates=len(ix),known_correct=sum(labels[i]==1 for i in ix),unknown=sum(labels[i]<0 for i in ix),first_known_correct_rank=rank,rr=0 if rank is None else 1/rank,hits={str(k):int(rank is not None and rank<=k) for k in spec['top_k']}))
 known=[i for i in indices if data[i]['status']=='passed' and labels[i]>=0 and valid[i]]
 auc=float(roc_auc_score(labels[known],pred[known])) if len(set(labels[known]))==2 else None
 positive=[r for r in records if r['known_correct']]
 return dict(passing_known_auc=auc,passing_known_count=len(known),unsupported_candidates=sum(not valid[i] for i in indices),defects=len(records),known_repairable=len(positive),mrr=float(np.mean([r['rr'] for r in positive])) if positive else None,hits={str(k):sum(r['hits'][str(k)] for r in positive) for k in spec['top_k']}),records
for variant in variants:
 actual=variant;xx=x;hh=h;widths=dims
 if variant.startswith('equal_'):
  if projected is None:
   px=project(x,256,991);parts=np.split(h,np.cumsum(dims)[:-1],axis=-1)
   if len(parts)==1:parts=[np.zeros((len(data),10,1),np.float32),parts[0]]
   ph=np.concatenate([project(t,256,992+i) for i,t in enumerate(parts)],axis=-1);projected=(px,ph)
  xx,baseh=projected;hh=baseh.copy() if variant=='equal_edit_large' else baseh
  if variant=='equal_edit_large':hh[:,:,:256]=0
  widths=[256,256];actual='fusion'
 records_by_seed=[];raw_members=[];seedmetrics=[]
 for seed in spec['seeds']:
  target=out/(variant+'-'+str(seed));npfile=target.with_suffix('.npy');timing=target.with_suffix('.seconds.npy');checkpoint=target.with_suffix('.pt')
  start=time.monotonic();attempts=[]
  if npfile.exists():raw=np.load(npfile)
  else:
   for attempt,batch in enumerate([64,32,16]):
    t=time.monotonic()
    try:
     options=dict(spec['training']);options.update(device='cuda',batch_size=batch,checkpoint=str(checkpoint),timing=str(timing))
     raw=train_head(actual,seed,frame,xx,hh,fit,val,widths,SimpleNamespace(**options));attempts.append(dict(attempt=attempt,batch=batch,seconds=time.monotonic()-t,error=None));break
    except torch.cuda.OutOfMemoryError:
     attempts.append(dict(attempt=attempt,batch=batch,seconds=time.monotonic()-t,error='cuda_oom'));torch.cuda.empty_cache()
   else:raise RuntimeError('Head training OOM after bounded batch reductions')
   with npfile.with_suffix('.partial').open('wb') as f:np.save(f,raw)
   npfile.with_suffix('.partial').replace(npfile)
   net=Scorer(actual,xx.shape[1],widths,spec['training']['attention_width'],spec['training']['hidden_width'],spec['training']['dropout'])
   params=sum(p.numel() for p in net.parameters());head_params=sum(p.numel() for p in net.head.parameters());del net
   save(target.with_suffix('.training.json'),dict(variant=variant,seed=seed,seconds=time.monotonic()-start,attempts=attempts,parameters=params,head_parameters=head_params,fit_candidates=int(fit.sum()),validation_candidates=int(val.sum()),early_stop='Validation AUC only',input_dimensions=[xx.shape[-1],widths],equal_slot_note='Absent small-model component has a zero slot; total head width and nominal parameter count stay fixed.' if variant.startswith('equal_') else None))
  p=expit(raw);m,d=evaluate(p,targets);vm,vd=evaluate(p,held)
  seedmetrics.append(dict(seed=seed,target=m,validation=vm));records_by_seed.append(d);raw_members.append(p)
  print(json.dumps(dict(stage=args.feature_set,variant=variant,seed=seed,done=True)),flush=True)
 average=np.mean(raw_members,axis=0);m,d=evaluate(average,targets);vm,vd=evaluate(average,held)
 goals=[]
 for goal in spec['retention_targets']:
  eligible=[k for k in spec['top_k'] if vm['known_repairable'] and vm['hits'][str(k)]/vm['known_repairable']>=goal]
  k=min(eligible) if eligible else None
  goals.append(dict(development_goal=goal,selected_k=k,development_goal_reached=k is not None,target_hits=None if k is None else m['hits'][str(k)],target_denominator=m['known_repairable']))
 summary.append(dict(variant=variant,ensemble=m,seed_metrics=seedmetrics,validation_selected_goals=goals))
 bydefect[variant]=dict(ensemble=d,per_seed=records_by_seed)
 with (out/(variant+'-scores.jsonl')).open('w') as f:
  for i in range(len(data)):f.write(json.dumps(dict(id=ids[i],defect=data[i]['defect'],split=data[i]['split'],score=float(average[i]),supported=bool(valid[i]),seed_scores=[float(p[i]) for p in raw_members]))+'\n')
 save(out/'summary.json',dict(status='in_progress',feature_set=args.feature_set,results=summary));save(out/'by-defect.json',bydefect)
paired=[]
for a,b in [('fusion','edit_large'),('fusion','mean'),('fusion','last'),('fusion','no_rank'),('equal_fusion','equal_edit_large')]:
 if a not in bydefect or b not in bydefect:continue
 aa={r['defect']:r for r in bydefect[a]['ensemble'] if r['known_correct']};bb={r['defect']:r for r in bydefect[b]['ensemble'] if r['known_correct']};assert set(aa)==set(bb)
 diff=np.array([aa[k]['rr']-bb[k]['rr'] for k in sorted(aa)])
 boot=np.random.default_rng(81208).choice(diff,(3000,len(diff))).mean(1) if len(diff) else np.array([0.])
 paired.append(dict(left=a,right=b,defects=len(diff),mean_rr_difference=float(diff.mean()) if len(diff) else None,descriptive_bootstrap95=np.quantile(boot,[.025,.975]).tolist(),scope='Defect-paired descriptive interval on previously inspected target projects; seeds reported separately.'))
save(out/'paired.json',paired);save(out/'summary.json',dict(status='completed',feature_set=args.feature_set,results=summary,paired=paired,unknown_candidates_retained=True,not_independent_confirmation=True,utc=utc()))
