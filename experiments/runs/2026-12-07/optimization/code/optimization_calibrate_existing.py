"""Isolate coherent calibration from retraining using frozen original heads."""
import argparse,csv,json
from pathlib import Path
import numpy as np
from optimization_score import read,save,metrics,fit_calibrator,calibrate,entropy,SEEDS

def run(args):
    args.output.mkdir(parents=True,exist_ok=True)
    rows=read(args.previous/'pool-v2/manifest.jsonl')
    for r in rows:r['group']=r['project']+'-'+str(r['bug'])
    dev=np.asarray([i for i,r in enumerate(rows) if r['split']!='test']);kept=[rows[i] for i in dev]
    byid={r['id']:i for i,r in enumerate(rows)};index={g:l for l,g in enumerate(dev)}
    settings=json.loads((args.previous/'scores/settings.json').read_text())
    summaries=[]
    for density,mode in [(1,'last'),(10,'fusion')]:
        source={r['id']:r for r in csv.DictReader((args.previous/'scores'/f'prefix-{density}.csv').open())}
        original_p=np.array([float(source[r['id']]['p']) for r in kept]);original_u=np.array([float(source[r['id']]['u']) for r in kept])
        oof=np.full((5,len(dev)),np.nan);folds=[]
        for fold,pieces in enumerate(settings['folds']):
            raw=np.stack([np.load(args.previous/'scores'/f'raw-{density}-{fold}-{seed}.npy') for seed in SEEDS])
            cal=np.asarray([byid[i] for i in pieces['calibration']]);y=np.asarray([rows[i]['correct'] for i in cal])
            params=fit_calibrator(raw[:,cal],y);members=calibrate(raw[:,dev],params)
            held_groups={rows[byid[i]]['group'] for i in pieces['out_of_fold']}
            held=[j for j,r in enumerate(kept) if r['group'] in held_groups]
            oof[:,held]=members[:,held];folds.append(members)
            save(args.output/f'coherent-{mode}-calibration-{fold}.json',params)
        absent=~np.isfinite(oof[0]);oof[:,absent]=np.mean(folds,axis=0)[:,absent]
        for name,p,u,members in [('legacy-'+mode,original_p,original_u,None),('coherent-'+mode,oof.mean(0),oof.std(0,ddof=1),oof)]:
            folder=args.output/name;folder.mkdir(exist_ok=True)
            ent=entropy(p);mi=np.zeros_like(p) if members is None else np.maximum(0,ent-entropy(members).mean(0))
            with (folder/'predictions.csv').open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=['id','project','bug','p','u','entropy','mi','score_seconds','feature_seconds']);writer.writeheader()
                for i,r in enumerate(kept):
                    old=source[r['id']]
                    writer.writerow(dict(id=r['id'],project=r['project'],bug=r['bug'],p=p[i],u=u[i],entropy=ent[i],mi=mi[i],
                        score_seconds=old['score_seconds'],feature_seconds=old['feature_seconds']))
            result=dict(name=name,**metrics(kept,p,u));save(folder/'metrics.json',result);summaries.append(result)
            if members is not None:
                with (folder/'members.npz').open('wb') as stream:np.savez(stream,members=members,ids=np.asarray([r['id'] for r in kept]))
    save(args.output/'summary.json',dict(models=summaries,scope='Development-only calibration ablation of frozen legacy heads. MI is undefined for inconsistent legacy p/u and is not evaluated for those variants.'))
    print(json.dumps(summaries,indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('previous',type=Path);p.add_argument('output',type=Path);run(p.parse_args())
