from expdata import *
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

def spans(c):
    for region,rep in zip(c['regions'],c['replacements'],strict=True):
        ctx=region['context'].splitlines(keepends=True)
        i=min(region['start'],16);j=i+region['stop']-region['start']
        src=region['original'].rstrip('\r\n')
        shown=''.join(ctx[i:j]).rstrip('\r\n')
        if shown.replace('\r\n','\n')!=src.replace('\r\n','\n'):
            raise ValueError('source_mismatch')
        yield ''.join(ctx[:i]),''.join(ctx[j:]),src,rep.rstrip('\r\n')

@torch.inference_mode()
def run(tag):
    data,_=getdata(tag)
    folder=HERE/tag;folder.mkdir(exist_ok=True)
    cp=folder/'entropy-parts';cp.mkdir(exist_ok=True)
    spool=POOL/'candidate-spool' if tag=='historical' else NEW/tag/'spool'
    t=time.monotonic()
    device='cuda' if torch.cuda.is_available() else 'cpu'
    name=HOME/'models'/MODEL
    tok=AutoTokenizer.from_pretrained(name,local_files_only=True)
    net=AutoModelForCausalLM.from_pretrained(name,local_files_only=True,dtype=torch.bfloat16 if device=='cuda' else torch.float32).to(device).eval()
    def encode(s):return tok.encode(s,add_special_tokens=False)
    pref,suff,mid=[encode('<|fim_'+k+'|>') for k in ('prefix','suffix','middle')]
    assert all(len(x)==1 for x in (pref,suff,mid)) and len(set(pref+suff+mid))==3
    newline=encode('\n')
    record('entropy_model',tag=tag,device=device,load_s=time.monotonic()-t)
    def loss(context,text,cache):
        key=(tuple(context),text)
        if key in cache:return cache[key]
        target=encode(text+'\n')
        clipped=len(target)>512
        if clipped:target=target[:512-len(newline)]+newline
        ids=torch.tensor([context+target],device=device)
        h=net.model(input_ids=ids,use_cache=False).last_hidden_state[0,len(context)-1:-1]
        total=0.
        for start in range(0,len(h),64):
            logits=net.lm_head(h[start:start+64]).float()
            total+=torch.nn.functional.cross_entropy(logits,ids[0,len(context)+start:len(context)+start+64],reduction='sum').item()
        value=(total/len(target),len(target),clipped)
        assert math.isfinite(value[0])
        cache[key]=value
        return value
    scores={};stats=[]
    for i,(bug,rr) in enumerate(sorted(groups(data).items())):
        p=cp/(bug+'.json')
        if not p.exists():
            start=time.monotonic();cache={};out={}
            for r in rr:
                cid=r['id'];obj=read(spool/(cid+'.json'))
                assert obj['defect']==bug and obj['id']==cid
                try:regions=list(spans(obj))
                except ValueError as e:
                    if str(e)!='source_mismatch':raise
                    out[cid]=dict(score=None,reason=str(e));continue
                values=[]
                for left,right,old,new in regions:
                    ctx=pref+encode(left)[-384:]+suff+encode(right)[:384]+mid
                    a=loss(ctx,old,cache);b=loss(ctx,new,cache)
                    values.append(dict(before=a,after=b,delta=a[0]-b[0]))
                assert values
                out[cid]=dict(score=float(np.mean([v['delta'] for v in values])),regions=values)
            save(p,dict(defect=bug,elapsed=time.monotonic()-start,unique_queries=len(cache),rows=out))
        d=read(p);assert set(d['rows'])=={r['id'] for r in rr}
        scores.update({k:v['score'] for k,v in d['rows'].items()})
        stats.append(d)
        if i%20==0:record('entropy_progress',tag=tag,defects=i+1,candidates=len(scores))
    save(folder/'entropy.json',scores)
    info=dict(candidates=len(scores),supported=sum(x is not None for x in scores.values()),clipped_regions=sum(int(x['before'][2] or x['after'][2]) for d in stats for v in d['rows'].values() for x in v.get('regions',[])),queries=sum(d['unique_queries'] for d in stats),scoring_seconds=sum(d['elapsed'] for d in stats))
    save(folder/'entropy-audit.json',info);record('entropy_done',tag=tag,**info)
if __name__=='__main__':run(sys.argv[1])
