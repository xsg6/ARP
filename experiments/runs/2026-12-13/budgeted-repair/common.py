from pathlib import Path
import os,sys,datetime,hashlib,json,subprocess,time,collections,re
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parent
HOME=BASE.parent
SRC=BASE/'reviewer-response-20261208'
OLD=BASE/'full-target-timing-20261209'
POOL=BASE/'full-suite-combined'
NEW=ROOT/'new'
PY=sys.executable
SEEDS=[11,23,37,53,71]
ARMS=['generation','light','single','multi','gate_single','gate_multi','gate_cost','light_cost','mean']
GEN=['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
MODEL='Qwen2.5-Coder-1.5B-Instruct'
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def lines(p):return [json.loads(x) for x in Path(p).read_text(encoding='utf-8').splitlines() if x.strip()]
def render(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,default=lambda a:a.tolist())
def write(p,s):
    p=Path(p);p.parent.mkdir(exist_ok=True,parents=True);t=p.with_name(p.name+'.tmp-'+str(os.getpid()))
    t.write_text(s,encoding='utf-8');t.replace(p)
def save(p,x):write(p,render(x)+'\n')
def jsonl(p,rs):write(p,''.join(render(x)+'\n' for x in rs))
def event(stage,**kw):
    row=dict(utc=now(),stage=stage,**kw)
    with (ROOT/'events.jsonl').open('a') as f:f.write(render(row)+'\n')
    print(render(row),flush=True)
def groups(rows,key='defect'):
    out=collections.defaultdict(list)
    for r in rows:out[r[key]].append(r)
    return dict(out)
def gpu():
    try:
        s=subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.free','--format=csv,noheader,nounits'],text=True)
        return sorted([dict(index=int(a),uuid=b.strip(),free=int(c)) for a,b,c in (l.split(',') for l in s.splitlines())],key=lambda x:-x['free'])
    except (OSError,subprocess.SubprocessError):return []
def placement(large=False,attempt=1):
    cards=gpu();minimum=18600 if large else 6600
    visible=[g for g in cards if g['free']>=minimum]
    if not large:visible=sorted(visible,key=lambda x:x['free'])
    if visible:visible=visible[:1]
    elif large:visible=[g for g in cards if g['free']>6500][:3]
    if attempt>=3:visible=[]
    return dict(visible=visible,inventory=cards,cuda=','.join(g['uuid'] for g in visible),reserve_gib=3 if attempt==1 else 5)
def norm(s):return ' '.join(re.findall(r'\w+|[^\w\s]',s,flags=re.UNICODE))
def change(a,b):
    a=norm(a).split();b=norm(b).split()
    i=0
    while i<min(len(a),len(b)) and a[i]==b[i]:i+=1
    j=0
    while j<min(len(a),len(b))-i and a[-j-1]==b[-j-1]:j+=1
    def select(v):
        z=v[max(0,i-16):len(v)-j+16]
        return ' '.join(z if len(z)<=200 else z[:100]+['<gap>']+z[-100:]) or '<empty>'
    return [select(a),select(b)]
def public_input(r):
    return {k:r[k] for k in ('id','defect','original','patch','gen_score','window')}
def semantic_id(r):return digest(render(r['window']))
def verify():
    for p,h in read(ROOT/'frozen.json')['files'].items():
        assert sha(ROOT/p)==h,p
def fullsuite():
    sys.path.insert(0,str(BASE/'full-analysis-code'))
    import full_suite
    full_suite.ENV['JAVA_TOOL_OPTIONS']='-Djava.awt.headless=true -Xmx2g -XX:ActiveProcessorCount=2'
    return full_suite
