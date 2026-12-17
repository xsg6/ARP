"""Server-only audit against D10 frozen records. No corpus output, no replay."""
from pathlib import Path
from transformers import AutoTokenizer
import json,hashlib,re
D=Path(__file__).resolve().parent
X=D.parent.parent/'expanded-validation-20261214'
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def index(rows):
    return [rows.index(x) for x in rows]
def model_key(pair):
    first,second=pair
    src='Original Java:'+chr(10)+first+chr(10)+'Proposed Java:'+chr(10)
    a=tok(src,add_special_tokens=False)['input_ids'][-512:]
    b=tok(second,add_special_tokens=False)['input_ids'][:512] or [tok.eos_token_id]
    pos=[len(a)-1+max(1,(j*len(b))//10) for j in range(1,11)]
    return a+b,pos
assert __debug__
tok=AutoTokenizer.from_pretrained(X.parent.parent/'models/Qwen2.5-Coder-1.5B-Instruct',local_files_only=True)
queue=load(X/'experiment_queue/20261214T103102Z/queue_state.json')['jobs']
blocks=load(X/'blocks.json')
dev={r['id'] for r in map(json.loads,(X/'subjects.jsonl').read_bytes().splitlines()) if r['phase']=='development'}
lock=load(D.parent/'d10/lock.json')
idx=load(D.parent/'e1/lock.json')['blocks']
assert len(idx)==24 and all(set(blocks[i])<=dev for i in idx)
for g,(name,pool) in enumerate([('qwen','Qwen2.5-Coder-7B-Instruct'),('deepseek','deepseek-coder-6.7b-instruct')]):
    logs=X/'pools'/pool
    p=load(D/(name+'_plans.json'))
    assert {b for i in idx for b in blocks[i]}==set(p) and len(p)==70
    chain=''.join(queue[f'{op}-{g}-{i}']['sha256'] for i in idx for op in ('predict','validate'))
    assert hashlib.sha256(chain.encode()).hexdigest()==lock['input_hash'][name]
    count=0
    for i in idx:
        f=logs/'validated'/f'{i}.jsonl'
        assert sha(f)==queue[f'validate-{g}-{i}']['sha256']
        rec=list(map(json.loads,f.read_bytes().splitlines()))
        for b in blocks[i]:
            items=sorted((r['id'],r['window']) for r in rec if r['defect']==b)
            assert len(items)==len(p[b]['order'])
            reps=[load(logs/'spool'/(k+'.json'))['replacements'] for k,w in items]
            lex=[[re.findall(r'\w+|[^\w\s]',text) for text in row] for row in reps]
            assert index(reps)==p[b]['exact']
            assert index(lex)==p[b]['arms']['lex']['groups']
            assert index([w for k,w in items])==p[b]['arms']['win']['groups']
            assert index([model_key(w) for k,w in items])==p[b]['arms']['tok']['groups']
            count+=len(items)
    print(name,'frozen input equivalence classes checked',count)
