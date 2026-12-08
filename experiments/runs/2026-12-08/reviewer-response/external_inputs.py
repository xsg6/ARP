from common import *
import concurrent.futures,sys,tempfile,signal,re
verify()
sys.path.insert(0,str(BASE/'full-analysis-code'))
import full_suite,javalang
data=rows()
roster={x['id']:x for x in map(json.loads,(BASE/'full-suite-combined/roster.jsonl').read_text().splitlines())}
bugs=sorted({x['defect'] for x in data})

def method_text(source,name):
    tree=javalang.parse.parse(source)
    node=next(n for _,n in tree.filter(javalang.tree.MethodDeclaration) if n.name==name and n.position)
    tokens=list(javalang.tokenizer.tokenize(source));start=next(i for i,t in enumerate(tokens) if t.position.line>=node.position.line and t.value=='{')
    depth=0;end=None
    for token in tokens[start:]:
        if token.value=='{':depth+=1
        elif token.value=='}':
            depth-=1
            if depth==0:end=token.position;break
    assert end
    lines=source.splitlines(keepends=True)
    return ''.join(lines[node.position.line-1:end.line-1])+lines[end.line-1][:end.column]

def one(bug):
    out=ROOT/'external/test-sources'/(bug+'.json')
    if out.exists():return
    item=roster[bug];pairs=re.findall(r'^--- ([\w.$]+)::([\w$]+)',item['failure'],flags=re.M)
    result=dict(defect=bug,tests=[],errors=[],buggy_revision=item['buggy_revision'])
    with tempfile.TemporaryDirectory(dir=ROOT/'work',prefix='test-source-') as d:
        repo=Path(d)/'repo';log=ROOT/'external/test-source-logs'/(bug+'.log');log.parent.mkdir(exist_ok=True)
        with log.open('w') as f:
            p=subprocess.Popen(full_suite.checkout_command(item['executable'],item,'b',repo),stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
            try:p.wait(timeout=300)
            except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
        if p.returncode:result['errors'].append('checkout_failed')
        else:
            for cls,method in pairs:
                try:
                    suffix=cls.split('$')[0].replace('.','/')+'.java'
                    candidates=[p for p in repo.rglob(cls.split('.')[-1].split('$')[0]+'.java') if p.as_posix().endswith(suffix)]
                    assert len(candidates)==1,(cls,len(candidates))
                    source,encoding=full_suite.decode_source(candidates[0].read_bytes())
                    text=method_text(source,method)
                    result['tests'].append(dict(name=cls+'::'+method,source=text,sha256=hashlib.sha256(text.encode()).hexdigest(),file=str(candidates[0].relative_to(repo))))
                except Exception as e:result['errors'].append(repr(e))
    result['supported']=bool(result['tests']);save(out,result)
    print(json.dumps(dict(defect=bug,test_sources=len(result['tests']),errors=result['errors'])),flush=True)

(ROOT/'external/test-sources').mkdir(exist_ok=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
    list(ex.map(one,bugs))
save(ROOT/'external/test-sources-complete.json',dict(defects=len(bugs),supported=sum(read(ROOT/'external/test-sources'/(b+'.json'))['supported'] for b in bugs),utc=utc()))
