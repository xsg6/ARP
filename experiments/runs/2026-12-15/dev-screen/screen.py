"""Offline, non-destructive development reranking. No training, GPU or compiler."""
from pathlib import Path
import sys, json, hashlib, time, re, collections, datetime, statistics
from collections import Counter
here=Path(__file__).resolve().parent
src=here.parent/'expanded-validation-20261214'
q=src/'experiment_queue'/'20261214T103102Z'
models=['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
arms=['light','single','mean','multi','light_cost','gate_cost']
def read(p): return json.loads(p.read_bytes())
def lines(p): return [json.loads(s) for s in p.read_bytes().splitlines() if s.strip()]
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

# Compare the net counts per edited file. A partial statement may be unbalanced by design.
tokens=re.compile(r"""//[^\r\n]*|/\*.*?\*/|"(?:[^"\\\r\n]|\\.)*"|'(?:[^'\\\r\n]|\\.)*'|/\*|\*/|["']|[(){}\[\]]""",re.S)
def balance(s):
    if '\\u' in s or '"""' in s: return None
    a=[0,0,0]
    for m in tokens.finditer(s):
        v=m[0]
        if v in ('/*','*/','"',"'"): return None
        if len(v)!=1: continue
        j='(){}[]'.index(v)
        a[j//2]+=1 if j%2==0 else -1
    return a
def flag(edits):
    delta=collections.defaultdict(lambda:[0,0,0])
    for f,old,new in edits:
        a,b=balance(old),balance(new)
        if a is None or b is None:return False
        for j in range(3):delta[f][j]+=b[j]-a[j]
    return any(any(v) for v in delta.values())
def check():
    assert flag([('a','foo(x);','foo(x;')])
    assert not flag([('a','if(x){','if(y){ // }')])
    assert not flag([('a','x','"{" /*(*/')])
    assert not flag([('a','','{'),('a','','}')])
    assert flag([('a','','{'),('b','','}')])
    assert not flag([('a','{','/*')])
    assert not flag([('a','{','\\u007b')])
    assert not flag([('a','','char c = \'}\';')])
    assert not flag([('a','','"a\\"["')])
def summarize(order,truth,charge):
    head=[truth[i] for i in order[:5]]
    rank=next((j for j,i in enumerate(order,1) if truth[i]['correct']==1),0)
    v=[sum(t['status']=='compile_failed' for t in head),sum(t['status']=='passed' for t in head),rank]
    elapsed=charge
    for i in order:
        elapsed+=float(truth[i]['seconds'])
        if truth[i]['correct']==1:break
    v+=[int(bool(rank) and elapsed<=t) for t in [180,600]]
    v.append(round(min(600,elapsed) if rank else 600,6))
    return v
def diagnostics(root,row):
    p=root/'validation-logs'/row['id']/str(row['attempts'])/'compile.log'
    if not p.is_file():return 'no_log'
    m=re.search(r'(?im)\.java:\d+:\s*(?:error:\s*)?([^\n]*)',p.read_text(errors='replace'))
    if not m:return 'unread'
    return next((v for v in ('cannot find symbol','incompatible types','illegal start','expected','end of file','not a statement','is already defined','unreachable','unreported exception','cannot be applied','unclosed','does not exist','has private access','missing return','non-static') if v in m[1].lower()),'other')
def analyze(name,indices,blocks,state):
    root=src/'pools'/name
    counts=Counter();errors=Counter();maskstat=Counter();records={};checks=hashlib.sha256()
    for i in indices:
        for stage,folder in [('predict','predictions'),('validate','validated')]:
            path=root/folder/f'{i}.jsonl'
            value=digest(path)
            assert value==state[f'{stage}-{1 if name.startswith("deepseek") else 0}-{i}']['sha256']
            checks.update(value.encode())
        pred=lines(root/'predictions'/f'{i}.jsonl')
        raw=lines(root/'validated'/f'{i}.jsonl')
        assert {r['defect'] for r in raw}<=set(blocks[i])
        assert {r['defect'] for r in pred}==set(blocks[i])
        truth={r['id']:r for r in raw}
        assert len(truth)==len(raw)
        for bug in blocks[i]:
            assert bug not in records
            byarm={r['arm']:r for r in pred if r['defect']==bug}
            pool=byarm['light']['order']
            assert sorted(pool)==sorted(r['id'] for r in raw if r['defect']==bug)
            edits={}
            for cid in pool:
                p=root/'spool'/(cid+'.json')
                c=read(p);assert c['defect']==bug and c['id']==cid
                edits[cid]=[(r['file'],r['original'],s) for r,s in zip(c['regions'],c['replacements'],strict=True)]
                checks.update(hashlib.sha256(json.dumps(edits[cid],sort_keys=True).encode()).digest())
            # Time only in-memory checks and reordering. Validation outcomes never enter the sort key.
            start=time.perf_counter_ns()
            mask={cid:flag(e) for cid,e in edits.items()}
            check_ns=time.perf_counter_ns()-start
            row={'n':len(pool),'flagged':sum(mask.values()),'check_ns':check_ns,'arms':{}}
            for arm in arms:
                a=byarm[arm];order=a['order']
                assert sorted(order)==sorted(pool)
                start=time.perf_counter_ns()
                alt=sorted(order,key=mask.__getitem__)
                sort_ns=time.perf_counter_ns()-start
                charge=float(a['resident'])
                row['arms'][arm]=[summarize(order,truth,charge),summarize(alt,truth,charge+(check_ns+sort_ns)/1e9),sort_ns]
            for cid in pool:
                v=truth[cid];status=v['status']
                counts[status]+=1
                if status=='compile_failed':errors[diagnostics(root,v)]+=1
                if mask[cid]:maskstat[status]+=1
                if v['correct']==1:
                    assert status=='passed'
                    if mask[cid]:maskstat['reference_match']+=1
            records[bug]=row
    summary={}
    for arm in arms:
        pairs=[r['arms'][arm] for r in records.values()]
        sides=[]
        for i in [0,1]:
            vs=[t[i] for t in pairs];ranks=[v[2] for v in vs if v[2]]
            sides.append(dict(compile_fail_top5=sum(v[0] for v in vs),passed_top5=sum(v[1] for v in vs),
                eligible_mrr=len(ranks),mrr=round(statistics.mean(1/r for r in ranks),6) if ranks else None,
                top1=ranks.count(1),top5=sum(r<=5 for r in ranks),hits180=sum(v[3] for v in vs),hits600=sum(v[4] for v in vs),
                mean_first_capped600=round(statistics.mean(v[5] for v in vs),6)))
        summary[arm]=dict(before=sides[0],after=sides[1],
            fewer_fail=sum(u[0]>v[0] for u,v,_ in pairs),more_fail=sum(u[0]<v[0] for u,v,_ in pairs),
            rank_losses=[bug for bug,r in records.items() if r['arms'][arm][0][2]<r['arms'][arm][1][2]],
            lost_hits=[bug for bug,r in records.items() if any(r['arms'][arm][0][j]>r['arms'][arm][1][j] for j in (3,4))])
    return dict(input_sha256=checks.hexdigest(),defects=len(records),slots5=sum(min(5,r['n']) for r in records.values()),
        validation=counts,first_error=errors,flagged=maskstat,summary=summary,records=records)
def main(which):
    check()
    if which=='test':return
    assert which in ('dev70','dev8')
    state=read(q/'queue_state.json')['jobs']
    blocks=read(src/'blocks.json')
    dev={r['id'] for r in lines(src/'subjects.jsonl') if r['phase']=='development'}
    assert len(dev)==78 and len(state)==630
    idx=[i for i,group in enumerate(blocks) if set(group)<=dev and (i<70)==(which=='dev70')]
    assert len(set(b for i in idx for b in blocks[i]))==int(which[3:])
    pending=[k for i in idx for g in range(2) for op in ['generate','validate','predict','evidence']
             if state[k:=f'{op}-{g}-{i}']['status']!='completed']
    if pending:print('pending',len(pending));return
    output=here/(which+'.json')
    if output.exists():
        assert read(output)['script']==digest(Path(__file__))
        print('already recorded',which);return
    info=dict(group=which,blocks=idx,script=digest(Path(__file__)),protocol=digest(here/'PLAN.md'),
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),models={})
    for name in models:
        info['models'][name]=analyze(name,idx,blocks,state)
    tmp=output.with_suffix('.partial')
    tmp.write_text(json.dumps(info,sort_keys=True,ensure_ascii=True,allow_nan=False)+'\n')
    tmp.replace(output)
    print(which,digest(output))
if __name__=='__main__':main(sys.argv[1])
