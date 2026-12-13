from policy import *
from sklearn.metrics import roc_auc_score,average_precision_score
def cache(data,folder):
    folder.mkdir(exist_ok=True,parents=True);handle=None;out=[];times=[]
    for i,r in enumerate(data):
        path=folder/(semantic_id(r)+'.npz')
        if not path.exists():
            if handle is None:
                t=time.monotonic();handle=load_decoder()
                event('decoder_ready',seconds=time.monotonic()-t,device=str(handle[1].get_input_embeddings().weight.device))
            t=time.monotonic();v=vector(r['window'],handle);dt=time.monotonic()-t
            tmp=path.with_suffix('.partial')
            with tmp.open('wb') as f:np.savez_compressed(f,v=v.astype('float16'),seconds=dt)
            tmp.replace(path)
        with np.load(path) as z:out.append(z['v']);times.append(float(z['seconds']))
        if (i+1)%250==0:event('vectors',done=i+1,total=len(data))
    return np.stack(out).astype('float32'),times
def train():
    sem=lines(ROOT/'semantic.jsonl');fit_light(lines(ROOT/'historical.jsonl'))
    X,times=cache(sem,ROOT/'cache')
    device='cuda' if torch.cuda.is_available() else 'cpu';x=torch.tensor(X,device=device)
    y=torch.tensor([r['correct'] for r in sem],dtype=torch.float32,device=device)
    ids=lambda part:[i for i,r in enumerate(sem) if r['part']==part]
    val=ids('validation');target=ids('target')
    report={};preds={};folder=ROOT/'heads';folder.mkdir(exist_ok=True)
    for ablation in ['all','no_developer','existing']:
        trainids=[i for i in ids('fit') if ablation=='all' or (ablation=='no_developer' and sem[i]['source'].lower() not in ['developer','dev']) or (ablation=='existing' and sem[i]['source']=='existing')]
        yy=y[trainids].cpu().numpy();assert len(set(yy))==2
        for mode in ['single','mean','multi']:
            members=[]
            for seed in SEEDS:
                name=f'{ablation}-{mode}-{seed}';path=folder/(name+'.pt')
                if not path.exists():
                    torch.manual_seed(seed);rng=np.random.default_rng(seed);model=Head(mode,X.shape[-1]).to(device)
                    opt=torch.optim.AdamW(model.parameters(),lr=0.0005,weight_decay=.01)
                    best=-1;stale=0;hist=[]
                    for epoch in range(1,31):
                        model.train()
                        for step in range(max(1,math.ceil(len(trainids)/32))):
                            ii=[int(rng.choice(np.asarray(trainids)[yy==k])) for k in [0,1] for _ in range(16)]
                            loss=nn.functional.binary_cross_entropy_with_logits(model(x[ii]),y[ii])
                            opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
                        model.eval()
                        with torch.no_grad():auc=roc_auc_score(y[val].cpu().numpy(),model(x[val]).cpu().numpy())
                        hist.append(float(auc))
                        if auc>best:
                            best=auc;stale=0;state={k:v.detach().cpu().clone() for k,v in model.state_dict().items()};best_epoch=epoch
                        else:stale+=1
                        if stale>=5:break
                    torch.save(dict(state=state,width=X.shape[-1],best_epoch=best_epoch,validation_auc=hist,seed=seed),path.with_suffix('.partial'))
                    path.with_suffix('.partial').replace(path)
                model=Head(mode,X.shape[-1]);model.load_state_dict(torch.load(path,map_location='cpu',weights_only=True)['state'])
                members.append(semantic([model],X[target]))
            scores=np.mean(members,axis=0);key=ablation+'-'+mode
            preds[key]=dict(zip([sem[i]['id'] for i in target],map(float,scores)))
            report[key]={}
            for scope in ['all','tool_only','existing','public']:
                sel=[j for j,i in enumerate(target) if scope=='all' or (scope=='existing' and sem[i]['source']=='existing') or (scope=='public' and sem[i]['source']!='existing') or (scope=='tool_only' and sem[i]['source'].lower() not in ['dev','developer'])]
                labs=np.asarray([sem[target[j]]['correct'] for j in sel]);ss=scores[sel]
                report[key][scope]=dict(n=len(sel),positives=int(labs.sum()),auc=float(roc_auc_score(labs,ss)) if len(set(labs))>1 else None,ap=float(average_precision_score(labs,ss)) if len(set(labs))>1 else None)
            event('heads',key=key,trained=5)
    save(ROOT/'semantic-predictions.json',preds)
    paired={}
    for scope in ['all','tool_only','existing']:
        rr=[sem[i] for i in target if scope=='all' or (scope=='tool_only' and sem[i]['source'].lower() not in ['developer','dev']) or (scope=='existing' and sem[i]['source']=='existing')]
        gg=groups(rr);rng=np.random.default_rng(20261213);samples=[]
        for _ in range(1000):
            ss=[z for b in rng.choice(sorted(gg),len(gg)) for z in gg[b]];labs=[x['correct'] for x in ss]
            if len(set(labs))>1:samples.append(roc_auc_score(labs,[preds['all-multi'][x['id']] for x in ss])-roc_auc_score(labs,[preds['all-single'][x['id']] for x in ss]))
        paired[scope]=dict(valid=len(samples),multi_minus_single95=np.quantile(samples,[.025,.975]).tolist() if samples else None)
    save(ROOT/'semantic-results.json',dict(utc=now(),models=report,paired=paired,heads=len(list(folder.glob('*.pt'))),frozen_encoder=MODEL,scope='Held-out-project passing patches, exploratory. Public and existing source subsets separated.'))
if __name__=='__main__':train()
