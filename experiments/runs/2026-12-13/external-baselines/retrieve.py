from expdata import *
sys.path.insert(0,str(SRC))
sys.modules.pop('common',None)
import apostle as ap

def run():
    data,_=getdata()
    split=read(SRC/'splits.json')['primary']
    roster={r['id']:r for r in lines(POOL/'roster.jsonl')}
    tok,net=ap.load_model('unixcoder-base')
    def embed(t):return ap.encoder_vector(t,tok,net)
    def tests(b):return [embed(x['source']) for x in read(SRC/'external/test-sources'/(b+'.json'))['tests']]
    history=[];refs={}
    for bug in split['fit_defects']:
        p=POOL/'references'/(bug+'.json')
        if not p.exists():continue
        queries=tests(bug)
        if not queries:continue
        orig='\n'.join(x['original'] for x in roster[bug]['regions'])
        fixed='\n'.join(read(p)['replacements'])
        v=embed(orig)-embed(fixed)
        if np.linalg.norm(v)<1e-12:continue
        refs[bug]=ap.unit(v)
        for j,x in enumerate(queries):
            history.append((bug+'-'+str(j),bug,ap.unit(x)))
    assert set(refs)==set(read(PREV/'apostle-coverage.json')['reference_ids'])
    assert not (set(refs)&set(groups(data)))
    audit={};scores={};strict={}
    for bug,rr in sorted(groups(data).items()):
        best=[]
        for q in tests(bug):
            best.append(sorted([(float(1/(1+np.linalg.norm(ap.unit(q)-v))),i,b) for i,b,v in history], key=lambda x:(-x[0],x[1]))[:5])
        audit[bug]=best
        def centers(threshold):
            blocks=[[s for s in ll if s[0]>=threshold] for ll in best]
            blocks=[g for g in blocks if g]
            if len(blocks)==1:return [np.mean([refs[b] for _,_,b in blocks[0]],axis=0)]
            out=[]
            for g in blocks:
                w=np.asarray([s-threshold for s,_,b in g])
                out.append(np.average([refs[b] for _,_,b in g],axis=0,weights=w if w.sum()>0 else None))
            return out
        strict_c=centers(.8);relaxed_c=centers(0.)
        for r in rr:
            cid=r['id'];v=read(A/(cid+'.json'))
            args=np.asarray(v['vector']),v['flags']
            scores[cid]=ap.score_patch(*args,relaxed_c)
            strict[cid]=ap.score_patch(*args,strict_c)
    folder=HERE/'historical';folder.mkdir(exist_ok=True)
    old=read(PREV/'apostle-scores.json')
    agreement=sum((old[c] is None)==(strict[c] is None) for c in old)
    info=dict(fitting_references=len(refs),history_tests=len(history),strict_support_agreement=agreement,old_n=len(old))
    for part in ['validation','target']:
        bugs=sorted({r['defect'] for r in data if r['part']==part})
        mx=[max(x[0] for g in audit[b] for x in g) for b in bugs if audit[b]]
        ids=[r['id'] for r in data if r['part']==part]
        info[part]=dict(total=len(ids),strict=sum(strict[c] is not None for c in ids),relaxed=sum(scores[c] is not None for c in ids),bugs_with_tests=len(mx),nearest_quantiles=np.quantile(mx,[0,.5,.95,1]).tolist())
    save(folder/'neighbors.json',audit);save(folder/'retrieval-audit.json',info)
    save(folder/'apostle_strict.json',strict);save(folder/'apostle_top5.json',scores)
    record('retrieval_done',**info)
if __name__=='__main__':run()
