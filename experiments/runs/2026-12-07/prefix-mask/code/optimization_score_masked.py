"""Development-only, defect-balanced scoring with coherent ensemble calibration."""
import argparse,csv,hashlib,json,math,time
from collections import defaultdict,Counter
from pathlib import Path
import numpy as np
import torch
from torch import nn
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.metrics import average_precision_score,roc_auc_score

SEEDS=(11,23,37,53,71)
MODES=('fusion5','fusion10')
from prefix_mask import extras,valid_mask

def sha(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
def read(path):return [json.loads(s) for s in path.read_text().splitlines()]
def save(path,value):
    temp=path.with_suffix('.partial');temp.write_text(json.dumps(value,indent=2)+'\n');temp.replace(path)
def entropy(p):
    p=np.clip(p,1e-12,1-1e-12);return -p*np.log(p)-(1-p)*np.log1p(-p)

def fit_calibrator(raw,y):
    center=raw.mean(1);scale=np.maximum(raw.std(1),1e-6)
    z=(raw-center[:,None])/scale[:,None]
    def objective(theta):
        members=expit(theta[0]*z+theta[1]);p=np.clip(members.mean(0),1e-9,1-1e-9)
        loss=-(y*np.log(p)+(1-y)*np.log1p(-p)).mean()+.0005*theta[0]**2
        common=(p-y)/(p*(1-p));local=members*(1-members)
        grad=np.array([(common*(local*z).mean(0)).mean()+.001*theta[0],(common*local.mean(0)).mean()])
        return loss,grad
    fit=minimize(objective,[1.,float(np.log((y.sum()+.5)/(len(y)-y.sum()+.5)))],jac=True,
                 method='L-BFGS-B',bounds=[(0.,None),(None,None)])
    if not fit.success:raise RuntimeError(str(fit.message))
    return dict(center=center.tolist(),scale=scale.tolist(),slope=float(fit.x[0]),intercept=float(fit.x[1]))

def calibrate(raw,params):
    z=(raw-np.asarray(params['center'])[:,None])/np.asarray(params['scale'])[:,None]
    return expit(z*params['slope']+params['intercept'])

class Network(nn.Module):
    def __init__(self,mode,edit_dim,widths):
        super().__init__();self.mode=mode;self.widths=widths
        self.edit_norm=nn.LayerNorm(edit_dim,elementwise_affine=False)
        self.norms=nn.ModuleList([nn.LayerNorm(w,elementwise_affine=False) for w in widths])
        self.attention=nn.ModuleList([nn.Sequential(nn.Linear(w,16),nn.Tanh(),nn.Linear(16,1,bias=False)) for w in widths]) if mode=='fusion' else nn.ModuleList()
        dim=edit_dim+(sum(widths) if mode!='edit' else 0)
        self.head=nn.Sequential(nn.Linear(dim,64),nn.GELU(),nn.Dropout(.1),nn.Linear(64,1))
    def forward(self,x,h):
        mask=valid_mask(h[:,:,-2]>0,h[:,:,-1])
        h=h[:,:,:-2]
        blocks=[self.edit_norm(x)]
        if self.mode!='edit':
            for i,t in enumerate(h.split(self.widths,dim=-1)):
                t=self.norms[i](t)
                blocks.append(t[:,-1] if self.mode=='last' else (self.attention[i](t).masked_fill(~mask[:,:,None],-torch.inf).softmax(1)*t).sum(1))
        return self.head(torch.cat(blocks,dim=-1)).flatten()

def train(mode,seed,rows,x,h,widths,train_ids,generated,output):
    torch.manual_seed(seed);rng=np.random.default_rng(seed)
    family='fusion' if mode.startswith('fusion') else mode
    density={'fusion3':[1,5,9],'fusion5':[1,3,5,7,9],'fusion10':list(range(10))}.get(mode,[9])
    net=Network(family,x.shape[1],widths).cuda();optimizer=torch.optim.AdamW(net.parameters(),lr=3e-4,weight_decay=.01)
    bygroup=defaultdict(list)
    for i in train_ids:bygroup[rows[i]['group']].append(i)
    groups=[np.asarray(ids,dtype=int) for _,ids in sorted(bygroup.items())]
    boot=rng.integers(len(groups),size=len(groups));bag=[groups[i] for i in boot]
    labels=np.asarray([r['correct'] if r['correct'] is not None else -1 for r in rows],dtype=int)
    assert labels[train_ids].min()>=0 and set(labels[train_ids])=={0,1}
    pos=[g[labels[g]==1] for g in bag];neg=[g[labels[g]==0] for g in bag]
    if not any(len(p) for p in pos):
        bag=groups;pos=[g[labels[g]==1] for g in bag];neg=[g[labels[g]==0] for g in bag]
    positive_groups=[i for i in range(len(bag)) if len(pos[i])]
    paired_groups=[i for i in positive_groups if len(neg[i])]
    negative_groups=[i for i in range(len(bag)) if len(neg[i])]
    assert positive_groups and paired_groups and negative_groups
    hard=[g[np.asarray([rows[i].get('status') in ('tests_failed','passed') and labels[i]==0 for i in g])] for g in bag]
    def negative(group):
        choices=hard[group] if len(hard[group]) and rng.random()<.7 else neg[group]
        return rng.choice(choices)
    def logits(ids):
        states=torch.empty(0,device='cuda') if mode=='edit' else torch.as_tensor(h[ids][:,density,:],device='cuda')
        return net(torch.as_tensor(x[ids],device='cuda'),states)
    losses=[]
    for epoch in range(12):
        net.train();total=[]
        for _ in range(max(1,math.ceil(len(train_ids)/64))):
            ids=[];pairs=[]
            for group in rng.choice(paired_groups,size=16):
                pairs.append((len(ids),len(ids)+1));ids.extend([rng.choice(pos[group]),negative(group)])
            ids.extend(rng.choice(pos[group]) for group in rng.choice(positive_groups,size=16))
            ids.extend(negative(group) for group in rng.choice(negative_groups,size=16))
            ids=np.asarray(ids);prediction=logits(ids)
            y=torch.as_tensor(labels[ids],device='cuda',dtype=torch.float32)
            loss=nn.functional.binary_cross_entropy_with_logits(prediction,y)
            if pairs:
                pairs=torch.tensor(pairs,device='cuda');p=prediction.sigmoid()
                loss=loss+.5*(.2-p[pairs[:,0]]+p[pairs[:,1]]).relu().mean()
            optimizer.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),1.);optimizer.step()
            total.append(float(loss.detach()))
        losses.append(float(np.mean(total)))
    net.eval();predictions=np.empty(generated);seconds=np.empty(generated)
    groups_to_score=defaultdict(list)
    for i in range(generated):groups_to_score[rows[i]['group']].append(i)
    with torch.inference_mode():
        for indices in groups_to_score.values():
            indices=np.asarray(indices);torch.cuda.synchronize();start=time.perf_counter()
            values=np.concatenate([logits(indices[s:s+64]).cpu().numpy() for s in range(0,len(indices),64)])
            torch.cuda.synchronize();seconds[indices]=(time.perf_counter()-start)/len(indices);predictions[indices]=values
    torch.save(dict(state={k:v.detach().cpu() for k,v in net.state_dict().items()},mode=mode,seed=seed,widths=widths,
        edit_dim=x.shape[1],epochs=12,density_indexes=density,representation='existing_prefixes_header_duplicate_mask_v1',parameter_count=sum(p.numel() for p in net.parameters())),output.with_suffix('.pt.partial'))
    output.with_suffix('.pt.partial').replace(output.with_suffix('.pt'))
    with output.with_suffix('.npz.partial').open('wb') as stream:np.savez(stream,raw=predictions,seconds=seconds)
    output.with_suffix('.npz.partial').replace(output.with_suffix('.npz'))
    save(output.with_suffix('.json'),dict(train_candidates=len(train_ids),train_defects=len(groups),
        positive=int(labels[train_ids].sum()),references=sum(rows[i].get('role')=='auxiliary_reference_only' for i in train_ids),
        bootstrap_defect_counts=dict(Counter(rows[g[0]]['group'] for g in bag)),training_loss=losses))
    del net,optimizer;torch.cuda.empty_cache()
    return predictions,seconds

def metrics(rows,p,u):
    known=np.asarray([i for i,r in enumerate(rows) if r['correct'] is not None]);y=np.asarray([rows[i]['correct'] for i in known])
    groups=defaultdict(list)
    for i,r in enumerate(rows):groups[r['group']].append(i)
    ranks=[];hits={k:0 for k in (1,3,5,10,20)}
    for ids in groups.values():
        ordered=sorted(ids,key=lambda i:(-p[i],rows[i]['id']))
        rank=next((j+1 for j,i in enumerate(ordered) if rows[i]['correct']==1),None)
        if rank is not None:
            ranks.append(rank)
            for k in hits:hits[k]+=rank<=k
    return dict(candidates=len(rows),known_labels=len(known),known_repairable_defects=len(ranks),
        retained_at_k=hits,mrr_known_repairable=float(np.mean([1/r for r in ranks])),
        candidate_brier=float(np.mean((p[known]-y)**2)),candidate_average_precision=float(average_precision_score(y,p[known])),
        candidate_auc=float(roc_auc_score(y,p[known])),mean_uncertainty=float(np.mean(u)),
        uncertainty_probability_correlation=float(np.corrcoef(p,u)[0,1]) if np.std(u)>0 else None)

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    all_original=read(args.previous/'pool-v2/manifest.jsonl');keep=[i for i,r in enumerate(all_original) if r['split']!='test']
    original=[all_original[i] for i in keep];generated=len(original)
    cache=np.load(args.previous/'features-batched.npz',allow_pickle=False)
    assert cache['ids'].tolist()==[r['id'] for r in all_original]
    full_x=cache['diff'];full_h=cache['prefix'];x=full_x[keep];h=full_h[keep];widths=list(map(int,cache['widths']))
    refs=read(args.references/'manifest.jsonl');encoded=read(args.references/'encoding-manifest.jsonl')
    extra=np.load(args.reference_cache,allow_pickle=False);assert extra['ids'].tolist()==[r['id'] for r in encoded]
    original_index={r['id']:i for i,r in enumerate(all_original)};extra_index={r['id']:i for i,r in enumerate(encoded)}
    canary=[]
    for r in encoded:
        if r.get('role')!='encoding_canary':continue
        old=original_index[r['id']];new=extra_index[r['id']]
        for name,a,b in [('edit',full_x[old],extra['diff'][new]),('prefix',full_h[old],extra['prefix'][new])]:
            a=a.ravel().astype(np.float64);b=b.ravel().astype(np.float64)
            cosine=float(a@b/(np.linalg.norm(a)*np.linalg.norm(b)));relative=float(np.linalg.norm(a-b)/np.linalg.norm(a))
            canary.append(dict(id=r['id'],block=name,cosine=cosine,relative_error=relative))
            assert cosine>.999 and relative<.025,(r['id'],name,cosine,relative)
    save(args.output/'encoding-canary.json',canary)
    del full_x,full_h
    ref_indices=[extra_index[r['id']] for r in refs]
    x=np.concatenate((x,extra['diff'][ref_indices]));h=np.concatenate((h,extra['prefix'][ref_indices]))
    rows=original+refs
    added,mask_seconds=extras(rows,args.previous.parent/'full-suite-combined/candidate-spool',args.previous.parent.parent/'models',args.output)
    h=np.concatenate((h,added),axis=-1)
    for r in rows:r['group']=r['project']+'-'+str(r['bug'])
    original_index={r['id']:i for i,r in enumerate(original)}
    old_settings=json.loads((args.previous/'scores/settings.json').read_text());folds=[]
    for old in old_settings['folds']:
        folds.append({name:np.asarray([original_index[i] for i in old[key]]) for name,key in [('train','train'),('stop','early_stop'),('cal','calibration'),('oof','out_of_fold')]})
    settings=dict(scope='Development-only. Test rows never scored or used for fitting/selection.',
        previous_manifest_sha256=sha(args.previous/'pool-v2/manifest.jsonl'),reference_manifest_sha256=sha(args.references/'manifest.jsonl'),
        reference_cache_sha256=sha(args.reference_cache),code_sha256=sha(Path(__file__)),seeds=SEEDS,modes=MODES,
        augmentation=[False],generated_candidates=generated,reference_candidates=len(refs),
        architecture='Matched hidden64/attention16/dropout0.1; metadata header and duplicate-position attention mask; all-masked fallback last',training='12 epochs, AdamW lr3e-4 wd0.01; defect bootstrap, 32 positive and 32 negative examples per batch; 16 within-defect ranking pairs; 70% preference for available compilable incorrect negatives',
        calibration='Shared monotone sigmoid fitted to ensemble mean probability; p and u derived from identical member probabilities')
    config=args.output/'settings.json'
    if config.exists() and json.loads(config.read_text())!=json.loads(json.dumps(settings)):raise ValueError('Changed score configuration')
    save(config,settings);summaries=[]
    for augment in (False,):
        for mode in MODES:
            name='masked-'+mode;folder=args.output/name;folder.mkdir(exist_ok=True)
            if (folder/'complete.json').exists():
                summaries.append(json.loads((folder/'metrics.json').read_text()));continue
            oof_members=np.full((5,generated),np.nan);oof_seconds=np.full(generated,np.nan);all_members=[];all_times=[]
            for fold,pieces in enumerate(folds):
                train_ids=np.r_[pieces['train'],pieces['stop']];cal=pieces['cal']
                train_groups={rows[i]['group'] for i in train_ids};cal_groups={rows[i]['group'] for i in cal}
                held_groups={rows[i]['group'] for i in pieces['oof']}
                assert not (train_groups&cal_groups or train_groups&held_groups or cal_groups&held_groups)
                if augment:
                    observed={(rows[i]['group'],rows[i]['patch']) for i in train_ids if rows[i]['correct']==1}
                    auxiliary=[i for i in range(generated,len(rows)) if rows[i]['group'] in train_groups and (rows[i]['group'],rows[i]['patch']) not in observed]
                    train_ids=np.r_[train_ids,auxiliary].astype(int)
                save(folder/f'fold-{fold}-roles.json',dict(train_ids=[rows[i]['id'] for i in train_ids],
                    calibration_ids=[rows[i]['id'] for i in cal],out_of_fold_groups=sorted(held_groups)))
                raws=[];timings=[]
                for seed in SEEDS:
                    path=folder/f'head-{fold}-{seed}'
                    if path.with_suffix('.npz').exists():
                        value=np.load(path.with_suffix('.npz'));raw,seconds=value['raw'],value['seconds']
                    else:raw,seconds=train(mode,seed,rows,x,h,widths,train_ids,generated,path)
                    raws.append(raw);timings.append(seconds)
                    print('Trained',name,fold,seed,flush=True)
                raw=np.stack(raws);params=fit_calibrator(raw[:,cal],np.asarray([rows[i]['correct'] for i in cal]))
                members=calibrate(raw,params);timing=np.sum(timings,axis=0)
                held=[i for i in range(generated) if rows[i]['group'] in held_groups]
                oof_members[:,held]=members[:,held];oof_seconds[held]=timing[held]
                all_members.append(members);all_times.append(timing);save(folder/f'calibration-{fold}.json',params)
            known=[i for i in range(generated) if rows[i]['correct'] is not None]
            assert np.isfinite(oof_members[:,known]).all()
            fallback=~np.isfinite(oof_members[0]);averaged=np.mean(all_members,axis=0)
            oof_members[:,fallback]=averaged[:,fallback];oof_seconds[fallback]=np.sum(all_times,axis=0)[fallback]
            p=oof_members.mean(0);u=oof_members.std(0,ddof=1);ent=entropy(p);mi=np.maximum(0,ent-entropy(oof_members).mean(0))
            with (folder/'members.npz').open('wb') as stream:np.savez(stream,ids=np.asarray([r['id'] for r in original]),members=oof_members)
            with (folder/'predictions.csv').open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=['id','project','bug','p','u','entropy','mi','score_seconds','feature_seconds','mask_preprocessing_seconds']);writer.writeheader()
                for i,r in enumerate(original):
                    extraction=float(cache['seconds'][keep[i]]) if mode!='edit' else float(cache['edit_seconds'][keep[i]])
                    writer.writerow(dict(id=r['id'],project=r['project'],bug=r['bug'],p=p[i],u=u[i],entropy=ent[i],mi=mi[i],
                        score_seconds=oof_seconds[i],feature_seconds=extraction+oof_seconds[i]+mask_seconds[i],mask_preprocessing_seconds=mask_seconds[i]))
            result=dict(name=name,augmentation=augment,mode=mode,**metrics(original,p,u));summaries.append(result)
            save(folder/'metrics.json',result);save(folder/'complete.json',dict(completed=time.time()));print(json.dumps(result),flush=True)
    generation=np.asarray([r['gen_score'] for r in original]);all_ranking=metrics(original,expit(generation),np.zeros(generated))
    ranking={k:all_ranking[k] for k in ('candidates','known_repairable_defects','retained_at_k','mrr_known_repairable')}
    save(args.output/'summary.json',dict(models=summaries,generator_ranking=ranking,scope=settings['scope']))
    save(args.output/'complete.json',dict(completed=time.time(),models=len(summaries)))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('previous','references','reference_cache','output'):parser.add_argument(name,type=Path)
    run(parser.parse_args())
