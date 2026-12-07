"""Fit grouped ensembles for every candidate and record uncertainty by seed."""
import argparse,csv,hashlib,json,time
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
import torch
from redo_pruning_design import design,fit_calibrator,calibrated
from redesign_scorer import train_head

def sha(path):
    return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    rows=pd.read_json(args.manifest,lines=True)
    rows['group']=rows.project.astype(str)+'-'+rows.bug.astype(str)
    rows['correct']=rows.correct.fillna(-1).astype(int)
    cache=np.load(args.cache,allow_pickle=False)
    if rows.id.tolist()!=cache['ids'].tolist(): raise ValueError('Feature IDs differ')
    diff=cache['diff'];prefix=cache['prefix'];widths=list(map(int,cache['widths']))
    known=np.flatnonzero(rows.split.ne('test') & rows.correct.ge(0))
    folds=design(rows,known,3,57,needs_early_stop=True)
    settings=dict(manifest_sha256=sha(args.manifest),cache_sha256=sha(args.cache),head_seeds=[11,23,37,53,71],
        folds=[{k:rows.id.iloc[v].tolist() for k,v in f.items()} for f in folds],
        options=dict(device=args.device,attention_width=64,hidden_width=512,dropout=.2,learning_rate=1e-3,
            weight_decay=1e-4,batch_size=64,epochs=30,patience=6,rank_weight=.5,rank_margin=.2),
        selection_scope='Known development labels; group-disjoint fitting, early stop, calibration and OOF selection',
        uncertainty='RMS of within-fold seed standard deviations after each fold calibration',
        feature_context=2048,densities=[1,3,5,10],
        code_sha256=sha(Path(__file__)),scorer_code_sha256=sha(Path(__file__).with_name('redesign_scorer.py')),
        scoring_cost='Measured final inference of each applied ensemble head, batched within defect; model loading and training excluded')
    config=args.output/'settings.json'
    if config.exists() and json.loads(config.read_text())!=settings:raise ValueError('Resume settings differ')
    config.write_text(json.dumps(settings,indent=2)+'\n')
    metrics=[]
    for density in settings['densities']:
        destination=args.output/f'prefix-{density}.csv'
        if destination.exists():
            print('Completed density exists',density,flush=True);continue
        indexes={1:[9],3:[1,5,9],5:[1,3,5,7,9],10:list(range(10))}[density]
        states=prefix[:,indexes,:]
        oof_p=np.full(len(rows),np.nan);oof_u=np.full(len(rows),np.nan);oof_prior=np.full(len(rows),np.nan)
        fold_ps=[];fold_vars=[];fold_times=[];oof_seconds=np.full(len(rows),np.nan)
        for number,pieces in enumerate(folds):
            raw=[];costs=[]
            for seed in settings['head_seeds']:
                path=args.output/f'raw-{density}-{number}-{seed}.npy'
                timing=args.output/f'timing-{density}-{number}-{seed}.npy'
                checkpoint=args.output/f'head-{density}-{number}-{seed}.pt'
                if path.exists(): scores=np.load(path)
                else:
                    scores=train_head('last' if density==1 else 'fusion',seed,rows,diff,states,
                        np.isin(np.arange(len(rows)),pieces['train']),np.isin(np.arange(len(rows)),pieces['early_stop']),
                        widths,SimpleNamespace(**settings['options'],timing=str(timing),checkpoint=str(checkpoint)))
                    with path.with_suffix('.tmp').open('wb') as f:np.save(f,scores)
                    path.with_suffix('.tmp').replace(path)
                raw.append(scores)
                costs.append(np.load(timing))
                print('Scored',density,number,seed,flush=True)
            logits=np.stack(raw)
            ids=pieces['calibration'];params=fit_calibrator(logits[:,ids].mean(0),rows.correct.iloc[ids].to_numpy())
            p=calibrated(logits.mean(0),params);variance=calibrated(logits,params).var(0,ddof=1)
            fold_ps.append(p);fold_vars.append(variance)
            fold_time=np.sum(costs,axis=0);fold_times.append(fold_time)
            groups=set(rows.group.iloc[pieces['out_of_fold']])
            held=np.flatnonzero(rows.split.ne('test') & rows.group.isin(groups))
            oof_p[held]=p[held];oof_u[held]=np.sqrt(variance[held]);oof_prior[held]=rows.correct.iloc[pieces['train']].mean()
            oof_seconds[held]=fold_time[held]
            (args.output/f'calibration-{density}-{number}.json').write_text(json.dumps(params,indent=2)+'\n')
        probability=np.mean(fold_ps,axis=0);uncertainty=np.sqrt(np.mean(fold_vars,axis=0))
        measured=np.isfinite(oof_p)
        probability[measured]=oof_p[measured];uncertainty[measured]=oof_u[measured]
        score_seconds=np.sum(fold_times,axis=0);score_seconds[measured]=oof_seconds[measured]
        if not np.isfinite(oof_p[known]).all():raise RuntimeError('Missing labeled OOF predictions')
        temporary=destination.with_suffix('.partial')
        with temporary.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=['id','project','bug','split','p','u','feature_seconds','extraction_seconds','score_seconds'])
            writer.writeheader()
            for i,row in rows.iterrows():
                writer.writerow(dict(id=row.id,project=row.project,bug=row.bug,split=row.split,p=probability[i],
                    u=uncertainty[i],feature_seconds=float(cache['seconds'][i]+score_seconds[i]),
                    extraction_seconds=float(cache['seconds'][i]),score_seconds=float(score_seconds[i])))
        temporary.replace(destination)
        metric=dict(density=density,development_brier=float(np.mean((oof_p[known]-rows.correct.iloc[known])**2)),
            prior_brier=float(np.mean((oof_prior[known]-rows.correct.iloc[known])**2)),scored_candidates=len(rows))
        metrics.append(metric)
        (args.output/f'metrics-{density}.json').write_text(json.dumps(metric,indent=2)+'\n')
        print(metric,flush=True)
    (args.output/'complete.json').write_text(json.dumps(dict(densities=settings['densities'],completed=time.time()))+'\n')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for name in ('manifest','cache','output'):ap.add_argument(name,type=Path)
    ap.add_argument('--device',default='cuda')
    run(ap.parse_args())

