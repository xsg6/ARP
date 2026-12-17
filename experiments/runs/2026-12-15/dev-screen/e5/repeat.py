"""E5. Group membership frozen before outcome replay."""
from pathlib import Path
from datetime import datetime,timezone
import struct, collections
from time import perf_counter_ns as tic
import math, hashlib, json, os, platform, sys
D=Path(__file__).resolve().parent
G=('qwen','deepseek')
P=('Codec','Csv','Gson','JacksonCore')
M=('light32','single','mean','multi','lex','win','tok')
ARMS=('light','cheap')+M
B=('full','180','600')
REG='277f4f6f4b4f1925c249b4a6a34145123661ae4d4e3c863aba3d9e7ca3b465c1'
INPUT={
  "e1/qwen_frozen.json": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
  "e1/qwen_events.json": "a26a563f2a4bee340844f20f8490fdad302782d0fb912bacd41c7e7d264e3c87",
  "d10/qwen_scores.json": "58db116e29a34a4854a6d8408cc107a8e2021ec6e764bb315e03ff0a4db0ad88",
  "e1/stop.py": "f048eb037ac9b2d069921200d6f19a9b34c2981551e6f44a51cc7120b3744dab",
  "e1/deepseek_frozen.json": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
  "e1/deepseek_events.json": "5fa030d1423c8cdb5ff1fbce383e189522690915b3f592b1ae1063deed8e1a94",
  "d10/deepseek_scores.json": "66d604909a23256423661464309c956198d4e5e596e4ece870fb9bfa97c5d760",
  "e2/deepseek_plans.json": "739c7a2c8a45d17d081e454025983143a788594c8940ec23e588828b8824ca46",
  "e2/qwen_plans.json": "3e0bb7036a5c445ad36e59668807dda4d3e6147696f5b8b34533a4fde0b78bf6",
  "e2/risk.py": "7fcf36e93450a044418219499e2d5666d6806362c0af1b33a8062be05b6c1433"
}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(p.read_bytes())
def save(k,o):
    with (D/(k+'.json')).open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(o,separators=(',',':'),allow_nan=False)+'\n')
def project(b):return b.split('-')[0]

BASE=D.parent.parent
X=BASE/'expanded-validation-20261214'
S=BASE/'budgeted-repair-20261213'
import sys
sys.path.insert(0,str(D.parent/'e1'))
from stop import compare
sys.path.insert(0,str(D.parent/'e2'))
from risk import outcomes, load_scores
sys.path.insert(0,str(S))
from transfer import convert
from common import norm,GEN,MODEL
def f32(x):return struct.pack('!f',x)
def group(items):
    by={}
    return [by.setdefault(v,i) for i,v in enumerate(items)]
def tokenize(w,tok):
    prefix='\n'.join(('Original Java:',w[0],'Proposed Java:',''))
    a=tok.encode(prefix,add_special_tokens=False)[-512:]
    b=tok.encode(w[1],add_special_tokens=False)[:512] or [tok.eos_token_id]
    return (tuple(a+b),tuple(len(a)+max(1,len(b)*j//10)-1 for j in range(1,11)))
def frozen_rows(g,data):
    dev={z['id'] for z in map(json.loads,(X/'subjects.jsonl').read_bytes().splitlines()) if z['phase']=='development'}
    blocks=read(X/'blocks.json')
    prior=read(D.parent/'e1'/'lock.json')
    idx=prior['blocks']
    assert len(dev)==78 and len(idx)==24 and set(data)=={b for i in idx for b in blocks[i]}<=dev
    jobs=read(X/'experiment_queue'/'20261214T103102Z'/'queue_state.json')['jobs']
    name=G.index(g)
    root=X/'pools'/GEN[name]
    h=''.join(jobs[f'{op}-{name}-{i}']['sha256'] for i in idx for op in ('predict','validate'))
    assert hashlib.sha256(h.encode()).hexdigest()==prior['input_hash'][g]
    for i in idx:
        pred=root/'predictions'/f'{i}.jsonl'
        assert sha(pred)==jobs[f'predict-{name}-{i}']['sha256']
        records=list(map(json.loads,pred.read_bytes().splitlines()))
        for b in blocks[i]:
            raw=data[b]
            scores={r['arm']:r['audit']['scores'] for r in records if r['defect']==b}
            ids=sorted(scores['light'])
            assert ids==sorted(read(root/'generation'/(b+'.json'))['ids'])
            for m in ('light','single','mean','multi','generation'):
                assert [scores[m][k] for k in ids]==(raw[m] if m=='generation' else raw[m]['score'])
            items=[]
            for k in ids:
                c=read(root/'spool'/(k+'.json'))
                assert c['id']==k and c['defect']==b and c['gen_score']==scores['generation'][k]
                items.append({key:c[key] for key in ('id','defect','gen_score','regions','replacements')})
            yield b,items

def lock_one(raw,items,base,tok):
    light=raw['light']
    assert len(items)==len(light['order'])
    assert base['keep']==[j for j in light['order'] if j in base['keep']]
    start=base['prep']+base['extra_ns']/1.e9
    arms=dict(light=dict(prep=light['prep'],ns=0),cheap=dict(prep=start,ns=0))
    for m in M:
        extra=raw[m]['prep'] if m in ('single','mean','multi') else 0.
        conversion=0
        t=tic()
        if m=='lex':keys=[tuple(norm(x) for x in v['replacements']) for v in items]
        elif m in ('win','tok'):
            keys=[tuple(convert(v)['window']) for v in items]
            conversion=tic()-t
            if m=='tok':keys=[tokenize(w,tok) for w in keys]
        elif m=='light32':keys=[f32(x) for x in light['score']]
        else:keys=[f32(v/l) for v,l in zip(raw[m]['score'],light['score'])]
        ids=group(keys)
        ns=tic()-t
        arms[m]=dict(prep=start+extra,ns=ns,groups=ids,conversion_ns=conversion)
    return dict(order=light['order'],keep=base['keep'],arms=arms,
                exact=group(tuple(v['replacements']) for v in items))
def record(failed,key,i,state):
    if state in ('compile_failed','tests_failed'):failed[key]=i

def trial(plan,m,ev,limit):
    arm=plan['arms'][m]
    cap=math.inf if limit=='full' else int(limit)
    groups=arm.get('groups')
    chosen=plan['order'] if m=='light' else plan['keep']
    prep=arm['prep']+arm['ns']/1e9
    spent=min(cap,prep)
    failed={};skips=[];completed=[]
    ns=0
    interrupted=None
    # Observations arrive only on completion. No correct labels enter this loop.
    for j in chosen:
        if spent>=cap:break
        if groups is not None:
            start=tic()
            key=groups[j]
            reason=failed.get(key)
            if reason is not None:skips.append([j,reason])
            elapsed=tic()-start
            ns+=elapsed
            spent=min(cap,spent+elapsed/1e9)
            if spent>=cap:
                if reason is not None:skips.pop()
                break
            if reason is not None:continue
        t=ev[j][0]
        if spent+t>cap:
            spent=cap
            interrupted=j
            break
        spent+=t
        completed.append([j,spent])
        if groups is not None and spent<cap:
            start=tic()
            record(failed,key,j,ev[j][1])
            elapsed=tic()-start
            ns+=elapsed
            spent=min(cap,spent+elapsed/1e9)
    # Offline evaluation only.
    passed=next((j for j,(i,t) in enumerate(completed,1) if ev[i][1]=='passed'),0)
    known=next((j for j,(i,t) in enumerate(completed,1) if ev[i][2]==1),0)
    first=completed[known-1][1] if known else None
    return dict(spent=spent,done=len(completed),skips=skips,interrupted=interrupted,ns=ns,
                plausible=passed,known=known,capped=first if known else (None if limit=='full' else cap))

def summarize(table,ev,plans,m):
    r={k:sum(v[k] for v in table.values()) for k in ('spent','done','ns')}
    r.update(group_ns=sum(v['arms'][m]['ns'] for v in plans.values()),
             prep=sum(v['arms'][m]['prep'] for v in plans.values()),
             projects={pr:sum(t['spent'] for b,t in table.items() if project(b)==pr) for pr in P},
             skipped=sum(len(t['skips']) for t in table.values()),
             capped_values=sum(t['capped'] is not None for t in table.values()),
             capped_total=sum(t['capped'] or 0 for t in table.values()))
    for attr in ('plausible','known'):r[attr]=sorted(b for b,t in table.items() if t[attr])
    dropped=[(b,j) for b,p in plans.items() for j in p['order'] if m!='light' and j not in p['keep']]
    skipped=[(b,i) for b,t in table.items() for i,k in t['skips']]
    for a,pairs in [('static',dropped),('dynamic',skipped)]:
        r[a]=dict(count=len(pairs),status=collections.Counter(ev[b][i][1] for b,i in pairs),
                 passed=[[b,i] for b,i in pairs if ev[b][i][1]=='passed'],
                 known=[[b,i] for b,i in pairs if ev[b][i][2]==1])
    return r
def evaluate(g):
    plans=read(D/(g+'_plans.json'))
    ev=outcomes(g)
    assert ev.keys()==plans.keys()
    results={};paired={}
    for limit in B:
        rr={m:{b:trial(p,m,ev[b],limit) for b,p in plans.items()} for m in ARMS}
        save(g+'_'+limit,rr)
        results[limit]={m:summarize(v,ev,plans,m) for m,v in rr.items()}
        paired[limit]={m:compare(rr['multi'],rr[m]) for m in ARMS if m!='multi'}
    no_loss=all(not results[c]['multi'][k][a] for c in B for k in ('static','dynamic') for a in ('passed','known'))
    def beats(ms):return all(paired[c][m]['advance'] for c in B[1:] for m in ms)
    return dict(results=results,paired=paired,advance=no_loss and beats(('light','cheap','light32')),
                beats_input=beats(('lex','win','tok')),beats_other_heads=beats(('single','mean')))
def sanity():
    ev=[[1,'compile_failed',0],[1,'passed',1],[1,'tests_failed',0],[1,'test_timeout',None],[1,'passed',1]]
    plan=dict(order=list(range(5)),keep=list(range(5)),arms={'multi':dict(groups=[0,0,2,3,3],prep=0.,ns=0)})
    a=trial(plan,'multi',ev,'full')
    assert a['skips']==[[1,0]] and a['known']==4 and a['done']==4
    plan['arms']['multi']['groups']=[0,1,1,1,0]
    assert trial(plan,'multi',ev,'full')['skips']==[[3,2],[4,0]]
    assert trial(plan,'multi',ev,'2')['known']==0
    assert group(['a','a','b','a'])==[0,0,2,0]
    assert len(f32(.3))==4
    print('M0 OK',stamp())
def run():
    assert not list(D.glob('*.json')) and os.nice(0)>=10 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert sha(D/'PLAN.md')==REG
    for path,h in INPUT.items():
        if not path.endswith('_events.json'):assert sha(D.parent/path)==h
    import transformers,tokenizers
    from transformers import AutoTokenizer
    start=tic()
    tok=AutoTokenizer.from_pretrained(BASE.parent/'models'/MODEL,local_files_only=True)
    meta=dict(run_id='run_20261217_3b6b9202',started=stamp(),phase='development',nice=os.nice(0),gpu=False,
              python=platform.python_version(),budgets=B,plan=REG,script=sha(Path(__file__)),
              tokenizer_init=(tic()-start)/1e9,tokenizer=type(tok).__name__,
              versions=[transformers.__version__,tokenizers.__version__],
              preprocessing={p:sha(S/p) for p in ('common.py','transfer.py','policy.py')})
    raw={g:load_scores(g) for g in G}
    assert raw['qwen'].keys()==raw['deepseek'].keys()
    save('lock',dict(locked=stamp(),inputs=INPUT,plan=REG,script=meta['script']))
    for g in G:
        old=read(D.parent/'e2'/(g+'_plans.json'))
        plans={b:lock_one(raw[g][b],items,old[project(b)]['choices'][b]['cheap'],tok)
               for b,items in frozen_rows(g,raw[g])}
        assert plans.keys()==raw[g].keys()
        save(g+'_plans',plans)
    save('sealed',dict(sealed=stamp(),plans={g:sha(D/(g+'_plans.json')) for g in G}))
    print('M1 OK',stamp())
    for path,h in INPUT.items():
        if path.endswith('_events.json'):assert sha(D.parent/path)==h
    meta['evaluation']=stamp()
    summary={g:evaluate(g) for g in G}
    save('summary',summary)
    meta.update(decision='candidate' if all(v['advance'] for v in summary.values()) else 'stop',
                attribution=all(v['advance'] and v['beats_other_heads'] and v['beats_input'] for v in summary.values()),
                finished=stamp(),artifacts={p.name:sha(p) for p in sorted(D.glob('*.json'))})
    save('run',meta)
    print('M2 OK',meta['decision'],stamp())
if __name__=='__main__':
    assert __debug__ and sys.argv[1:] in (['sanity'],['run'])
    if sys.argv[1]=='sanity':sanity()
    else:run()
