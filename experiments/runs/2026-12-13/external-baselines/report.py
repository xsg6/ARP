from expdata import *
from sklearn.metrics import roc_auc_score,average_precision_score
from evaluate import replay_one

def good(x):return x is not None and math.isfinite(x)
def order(rr,byid):
    def key(r):
        v=byid[r['id']]
        return (not good(v),-v if good(v) else -r['gen_score'],r['id'])
    return [r['id'] for r in sorted(rr,key=key)]
def interval(d):
    if not d:return None
    a=np.asarray(d,dtype=float)
    boot=np.random.default_rng(20261213).choice(a,(3000,len(a))).mean(axis=1)
    return dict(n=len(a),mean=float(a.mean()),wins=int((a>0).sum()),losses=int((a<0).sum()),ci95=np.quantile(boot,[.025,.975]).tolist())
def pool_metrics(rr,scores,bugs,scope,cal=None):
    truth={r['id']:r for r in rr};groups0=groups(rr)
    eligible=[r for r in rr if r['correct']==1]
    reply=dict(candidates=len(rr),target_defects=len(bugs),with_candidates=len(groups0),
        known_positive=len(eligible),repairable=len(groups(eligible)),unknown=sum(r['correct'] is None for r in rr),
        arms={},paired={})
    all_rows=[];profiles={}
    for m,byid in scores.items():
        assert not (set(truth)-set(byid)),m
        n=sum(good(byid[c]) for c in truth)
        if not n:
            reply['arms'][m]=dict(support=0,valid=False)
            continue
        rows=[];profiles[m]=rows
        for bug in bugs:
            g=groups0.get(bug,[])
            ids=order(g,byid)
            ranks=[i+1 for i,c in enumerate(ids) if truth[c]['correct']==1]
            supported=[byid[c] for c in ids if good(byid[c])]
            row=dict(defect=bug,method=m,scope=scope,n=len(g),support=len(supported),distinct=len(set(supported)),ranks=ranks,rr=1/ranks[0] if ranks else 0.)
            for budget in [180,600,1800]:
                one=replay_one(ids,truth,0,budget)
                row['hit'+str(budget)]=int(one['hit'])
                row['attempts'+str(budget)]=one['attempted']
                row['unknown'+str(budget)]=int(one['unknown_pass'])
            rows.append(row)
        all_rows.extend(rows)
        positives=[r for r in rows if r['ranks']]
        metrics=dict(valid=True,support=n,positive_support=sum(good(byid[x['id']]) for x in eligible),
            all_tied=sum(r['support']>1 and r['distinct']==1 for r in rows),
            mrr=float(np.mean([r['rr'] for r in positives])) if positives else None,
            hits={str(k):sum(r['ranks'][0]<=k for r in positives) for k in [1,5,10,20]},
            replay={str(b):{key:sum(r[key+str(b)] for r in rows) for key in ['hit','attempts','unknown']} for b in [180,600,1800]})
        if cal and all(x['id'] in byid for x in cal):
            dev={r['id']:r for r in cal}
            correct=sorted(i+1 for g in groups(cal).values() for i,c in enumerate(order(g,byid)) if dev[c]['correct']==1)
            if correct and any(good(byid[c]) for c in dev):
                k=correct[math.ceil(.95*len(correct))-1]
                metrics['goal95']=dict(k=k,val_total=len(correct),val_kept=sum(x<=k for x in correct),kept=sum(j<=k for r in rows for j in r['ranks']),hit=sum(r['ranks'][0]<=k for r in positives),selected=sum(min(k,r['n']) for r in rows))
        reply['arms'][m]=metrics
    for left in ['thesis_full','multi','gate_cost','generation']:
        if left not in profiles:continue
        for right in profiles:
            if left==right:continue
            pairs=list(zip(profiles[left],profiles[right],strict=True))
            assert all(a['defect']==b['defect'] and bool(a['ranks'])==bool(b['ranks']) for a,b in pairs)
            reply['paired'][left+'__minus__'+right]=dict(mrr=interval([a['rr']-b['rr'] for a,b in pairs if a['ranks']]),
                hit600_rate=interval([a['hit600']-b['hit600'] for a,b in pairs]))
    return reply,all_rows

def from_npz(p):
    with np.load(p) as z:
        ids=z['ids'].tolist();values=z['scores'].tolist()
        flags=z['supported'].tolist() if 'supported' in z else [True]*len(ids)
        return {i:(v if flag and good(v) else None) for i,v,flag in zip(ids,values,flags,strict=True)}
def main(tag):
    d,bugs=getdata(tag)
    rr=[r for r in d if r['part']=='target'];cal=[r for r in d if r['part']=='validation']
    folder=HERE/tag;folder.mkdir(exist_ok=True)
    files=[PREV/'replay'/tag/'orders.jsonl']
    if (folder/'validation-orders.jsonl').exists():files.append(folder/'validation-orders.jsonl')
    obs=[r for f in files for r in lines(f)]
    scores=collections.defaultdict(dict)
    for o in obs:
        vals=o['audit']['scores']
        assert sorted(vals,key=lambda c:(-vals[c],c))==o['order']
        scores[o['arm']].update(vals)
    assert all(scores['generation'][r['id']]==r['gen_score'] for r in rr)
    if tag=='historical':
        assert all(read(ODS.parent.parent/'split.json')[k]==v for k,v in read(SRC/'splits.json')['primary'].items() if k.endswith('_defects'))
        scores['ods']={r['id']:r['score'] if r['supported'] else None for r in lines(ODS)}
        for variant in ('passing','full'):
            scores['compass_'+variant]=from_npz(C/(variant+'-scores.npz'))
            key='primary-'+variant+'-fusion-10-attention-rank.npz'
            scores['thesis_'+variant]=from_npz(SRC/'results'/key)
        for key in ['apostle_strict','apostle_top5']:
            scores[key]=read(folder/(key+'.json'))
    for key in ['entropy','compass406']:
        if (folder/(key+'.json')).exists():scores[key]=read(folder/(key+'.json'))
    if 'compass406' in scores:
        # Matched control with the same low-cost classifier, runtime prediction and gate choices.
        for k in ['light','light_cost']:
            if k=='light':
                scores['light_compass406']={cid:s*(.5+scores['compass406'][cid]) for cid,s in scores[k].items()}
            else:
                called={c for o in obs if o['arm']=='gate_cost' for c in o['audit']['selected']}
                scores['gate_compass406_cost']={cid:s*(.5+scores['compass406'][cid] if cid in called else 1.) for cid,s in scores[k].items()}
    result,rows=pool_metrics(rr,scores,bugs,'full',cal)
    report=dict(tag=tag,utc=now(),kind='Exploratory. Replay uses archived validation seconds only for every method. No live timing.',full=result)
    if 'ods' in scores:
        subset=[r for r in rr if good(scores['ods'][r['id']])]
        report['ods_subset'],more=pool_metrics(subset,scores,bugs,'ods_supported')
        rows+=more
        shared=[r for r in rr if all(good(s[r['id']]) for m,s in scores.items() if m!='apostle_strict')]
        report['shared'],more=pool_metrics(shared,scores,bugs,'all_supported_except_strict')
        rows+=more
    jsonl(folder/'by-defect.jsonl',rows)
    jsonl(folder/'rank-inputs.jsonl',[dict(id=r['id'],defect=r['defect'],part=r['part'],seconds=r['seconds'],status=r['status'],correct=r['correct'],scores={m:s.get(r['id']) for m,s in scores.items()}) for r in d])
    save(folder/'results.json',report)
    compact={m:[v.get('support'),v.get('hits',{}).get('1'),v.get('hits',{}).get('5'),round(v.get('mrr') or 0,4),v.get('replay',{}).get('600',{}).get('hit')] for m,v in result['arms'].items()}
    record('report',tag=tag,columns='support top1 top5 mrr replay600',metrics=compact)

def semantic():
    rows=[r for r in lines(PREV/'semantic.jsonl') if r['part']=='target']
    pred={k:v for k,v in read(PREV/'semantic-predictions.json').items() if k.startswith('all-')}
    pred['compass406']=read(HERE/'matched/semantic.json')
    assert all(set(v)=={r['id'] for r in rows} for v in pred.values())
    out={}
    for key in ['all','tool_only','existing']:
        g=[r for r in rows if key=='all' or (key=='tool_only' and r['source'].lower() not in ('dev','developer')) or (key=='existing' and r['source']=='existing')]
        buckets=groups(g);ss=[v for v in buckets.values() if len(set(r['correct'] for r in v))==2]
        y=np.asarray([r['correct'] for r in g])
        v={m:np.asarray([p[r['id']] for r in g]) for m,p in pred.items()}
        info=dict(rows=len(g),positive=int(y.sum()),defects=len(buckets),pairable=len(ss),metrics={})
        for m,arr in v.items():
            ranks=[next(i+1 for i,r in enumerate(sorted(block,key=lambda r:(-pred[m][r['id']],r['id']))) if r['correct']==1) for block in ss]
            info['metrics'][m]=dict(auc=float(roc_auc_score(y,arr)),ap=float(average_precision_score(y,arr)),pairable_mrr=float(np.mean(1/np.array(ranks))) if ranks else None)
        samples=[];gen=np.random.default_rng(20261213)
        idx={b:i for i,b in enumerate(sorted(buckets))};bid=np.asarray([idx[r['defect']] for r in g])
        for i in range(3000):
            weights=np.bincount(gen.integers(0,len(idx),len(idx)),minlength=len(idx))[bid]
            if len(set(y[weights>0]))<2:continue
            samples.append(roc_auc_score(y,v['all-multi'],sample_weight=weights)-roc_auc_score(y,v['compass406'],sample_weight=weights))
        info['multi_minus_compass_auc']=dict(delta=info['metrics']['all-multi']['auc']-info['metrics']['compass406']['auc'],valid=len(samples),ci95=np.quantile(samples,[.025,.975]).tolist() if samples else None)
        out[key]=info
    save(HERE/'matched/report.json',out)
    record('semantic_report',metrics=out['all'])
if __name__=='__main__':
    main(sys.argv[1])
    if sys.argv[1]=='historical' and (HERE/'matched/semantic.json').exists():semantic()
