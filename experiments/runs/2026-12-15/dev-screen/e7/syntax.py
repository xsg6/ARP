"""E7 single serial development worker. All diagnostic text stays in memory."""
from pathlib import Path
from time import perf_counter_ns as tic
from collections import Counter
import sys,os,subprocess,json,struct,re,platform,tempfile
import xml.etree.ElementTree as ET
D=Path(__file__).resolve().parent
SIX=D.parent/'e6'
sys.path.insert(0,str(SIX))
import prepare as six
from prepare import old,read,sha,stamp,common,F,E,G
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
 "e2/risk.py": "7fcf36e93450a044418219499e2d5666d6806362c0af1b33a8062be05b6c1433",
 "e1/lock.json": "d8415a62223c6a3e0f0a9df3014d658666a4f8e0ff8aabd175e0ab8e49eaa567",
 "d10/lock.json": "1a0593b5a2f8508879f9680651050f1f7cd1cc9bcace14bdc3a47a3e642793e1",
 "e5/repeat.py": "c5ceae2277098c7fa406e01bf7f2f2d0998b60d8ce390e77e903819b0cd5188d",
 "e5/run.json": "11f23fadbf6ab330e89464c5046add839d1d5003d5de6a513ee2aa5f22ae69e1",
 "e5/qwen_plans.json": "c30b9149a5cdfc822d8a4d162322fbfd5f0cf85b4fc792b0def725cb7a92882b",
 "e5/deepseek_plans.json": "20f9cace8d399d99448808d7f00746d3d471e913a430ac8924a66dc5bde086b9",
 "e6/prepare.py": "0668f26d2e66a80bec6d2d29fc8cf8931233c139118926082aef9b0ff8ddd874",
 "e6/run.json": "f0ee1edfa50ac57fe38872f793e21c1bd2d99eb75ee3eed66f0e61b15211243e",
 "e6/lock.json": "ae334113ab24cb89ccd7ebf7a61f23dee9b6dbc8550021f0ad8962a1087936fc"
}
REG='61772bf3872113758c19a240ec9fec175f2fc2b8358b2726fd5644818b122476'
JAVA='256d87d5a315d682e74926368c33fb136f319ef7ae592a66f2c1bca51ce4a2d8'
RID='run_20261218_74429a97'
ARMS=('window','text','all')
JDK=Path(F.ENV['JAVA_HOME'])
def save(k,v):
    file=D/(k+'.json')
    assert not file.exists()
    tmp=file.with_suffix('.pending')
    tmp.write_text(json.dumps(v,separators=(',',':'),allow_nan=False)+'\n')
    tmp.replace(file)
def caps():
    assert __debug__ and os.nice(0)>=10 and os.environ['CUDA_VISIBLE_DEVICES']==''
    assert not (D/'sealed.json').exists()
    assert sha(D/'PLAN.md')==REG and sha(D/'ParseOnly.java')==JAVA
    for k,h in INPUT.items():
        if not k.endswith('_events.json'):assert sha(D.parent/k)==h
    assert sha(Path(F.__file__))==read(SIX/'lock.json')['evaluator']
    for k,h in read(E/'run.json')['preprocessing'].items():assert sha(six.S/k)==h
    cmd=[JDK/'bin/java','-XshowSettings:properties','-version']
    text=subprocess.check_output(cmd,env=F.ENV,stderr=subprocess.STDOUT,text=True)
    assert 'java.version = 1.8.0_514' in text and 'file.encoding = UTF-8' in text
    assert (D/'bin/ParseOnly.class').is_file() and (JDK/'lib/tools.jar').is_file()
    return {p.name:sha(p) for p in sorted((D/'bin').glob('ParseOnly*.class'))}
def run_java(level,docs):
    raw=[x.encode('utf-8') for x in docs]
    data=struct.pack('>I',len(raw))+b''.join(struct.pack('>I',len(t))+t for t in raw)
    cmd=[JDK/'bin/java','-XX:ActiveProcessorCount=1','-XX:+UseSerialGC','-XX:TieredStopAtLevel=1',
         '-Xmx384m','-cp',str(D/'bin')+os.pathsep+str(JDK/'lib/tools.jar'),'ParseOnly',level]
    try:
        out=subprocess.run(cmd,input=data,cwd=D,env=F.ENV,stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL,timeout=75,check=True)
        v=out.stdout.decode('ascii').splitlines()
        if len(v)!=len(raw) or not all(re.fullmatch(r'ok|exception|uncertain|error:compiler[.]err[.][a-zA-Z0-9_.,-]+',x) for x in v):
            return ['exception']*len(raw)
        return v
    except subprocess.TimeoutExpired:return ['timeout']*len(raw)
    except (OSError,subprocess.CalledProcessError,UnicodeError):return ['exception']*len(raw)
def config(repo,b,files):
    base=repo/'gson' if b.startswith('Gson-') else repo
    project=b.split('-')[0]
    frameworks=common.HOME/'tools/defects4j/framework/projects'
    wrapper=ET.parse(frameworks/project/(project+'.build.xml'))
    expected='$'+'{d4j.workdir}/'+(base/'build.xml').relative_to(repo).as_posix()
    if [x.get('file') for x in wrapper.iter('import')]!=[expected]:raise ValueError
    if any(x.get('name')=='compile' for x in wrapper.iter('target')):raise ValueError
    top=ET.parse(base/'build.xml')
    if [x.get('file') for x in top.iter('import')]!=['maven-build.xml']:raise ValueError
    tree=ET.parse(base/'maven-build.xml')
    route=top.findall("target[@name='compile']")
    if len(route)!=1 or len(route[0]) or route[0].get('depends')!=tree.getroot().get('name','')+'.compile':raise ValueError
    targets=tree.findall("target[@name='compile']")
    if len(targets)!=1 or any(k in targets[0].attrib for k in ('if','unless')):raise ValueError
    tasks=[x for x in targets[0].findall('javac') if x.get('destdir')=='$'+'{maven.build.outputDir}']
    if len(tasks)!=1:raise ValueError
    task=tasks[0]
    if any(k in task.attrib for k in ('includes','excludes','includesfile','excludesfile','compiler','srcdir')):raise ValueError
    if [x.tag for x in task]!=['src','classpath']:raise ValueError
    if [v.get('location') for v in task.findall('src/pathelement')]!=['$'+'{maven.build.srcDir.0}']:raise ValueError
    props=[x.get('value') for x in tree.findall("property[@name='maven.build.srcDir.0']")]
    if len(props)!=1 or props[0] not in ('gson/src/main/java','src/main/java','src/java'):raise ValueError
    overrides=[s.split('=',1)[1].strip() for s in (base/'maven-build.properties').read_text().splitlines()
               if s.startswith('maven.build.srcDir.0=')]
    if any(value!=props[0] for value in overrides):raise ValueError
    root=(repo/props[0]).resolve()
    if not root.is_relative_to(repo.resolve()) or not root.is_dir():raise ValueError
    if not all((repo/k).resolve().is_relative_to(root) and k.endswith('.java') for k in files):raise ValueError
    level=task.get('source','')
    enc=task.get('encoding','UTF-8').lower()
    if level not in ('1.5','1.6','1.7','1.8') or task.get('target')!=level or task.get('fork')!='false':raise ValueError
    if enc not in ('utf-8','iso-8859-1') or task.findall('compilerarg'):raise ValueError
    return level,enc,props[0]
def original_docs(base,enc):
    orig=[]
    for path,(encoding,lines) in sorted(base.items()):
        value=''.join(lines)
        if not path.endswith('.java') or encoding!='utf-8' or value.encode(encoding).decode(enc)!=value:raise ValueError
        orig.append(value)
    if not orig:raise ValueError
    return orig
def verdict(states):
    for status in ['timeout','exception','uncertain']:
        if status in states:return status
    if not states:return 'uncertain'
    return 'reject' if any(x.startswith('error:') for x in states) else 'retain'
def diagnose(b,repo,items,chosen):
    try:
        level,enc,root=config(repo,b,{r['file'] for i in chosen for r in items[i]['regions']})
    except (ET.ParseError,OSError,ValueError):
        return {},'configuration'
    try:
        base=six.readbase(repo,items)
        orig=original_docs(base,enc)
    except (ValueError,OSError):
        return {},'source'
    docs=list(orig);bounds={};states={};codes={}
    for i in chosen:
        try:
            pair=six.render(base,items[i])
            if any(t.encode('utf-8').decode(enc)!=t for path,t in pair):raise ValueError
            bounds[i]=(len(docs),len(docs)+len(pair))
            docs.extend(t for path,t in pair)
        except ValueError:states[i]='source'
    t=tic()
    values=run_java(level,docs)
    jvm=tic()-t
    ok=all(v=='ok' for v in values[:len(orig)])
    for i,(start,end) in bounds.items():
        status=values[start:end]
        states[i]=verdict(status) if ok else 'original'
        if states[i]=='reject':
            codes[i]=sorted({k for r in status if r.startswith('error:') for k in r[6:].split(',')})
    return dict(source=level,encoding=enc,production_root=root,jvm_ns=jvm,states=states,codes=codes,submitted=list(bounds),
                originals=values[:len(orig)],files=len(docs)),'ok'
def arm(b,repo,items,p,name):
    t=tic()
    keep=p['keep']
    win='win' if name=='window' else 'lex'
    if name=='all':chosen=list(keep)
    else:
        ids=p['arms'][win]['groups']
        counts=Counter(ids[i] for i in keep)
        chosen=[i for i in keep if counts[ids[i]]>=2]
    result={};why='none'
    if chosen:
        if repo is None:why='checkout'
        else:result,why=diagnose(b,repo,items,chosen)
    if why!='ok':result=dict(states={i:why for i in chosen},codes={},jvm_ns=0,originals=[],submitted=[])
    order=[i for i in keep if result['states'].get(i)!='reject']
    result.update(check=chosen,order=order,condition=why)
    result['ns']=tic()-t
    return result
def check_arms(arms):
    discrepancies=[]
    for m in ('window','text'):
        a=arms[m];allr=arms['all']
        for i in a['check']:
            if a['states'][i]!=allr['states'][i] or a['codes'].get(i)!=allr['codes'].get(i):
                discrepancies.append([m,i])
    return discrepancies
def one(b,data):
    checkout=0;repo=None;rep={}
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        d=Path(tmp)
        if any(data[g][b][1]['keep'] for g in G):
            c=read(common.NEW/'roster'/(b+'.json'))
            assert c['project']+'-'+str(c['bug'])==b and c['project'] in old.P and c['harness']=='2.0.1/java8'
            assert Path(c['executable']).resolve().is_relative_to(common.HOME.resolve())
            for g in G:assert all(x['regions']==c['regions'] for x in data[g][b][0])
            t=tic()
            rc,_=F.timed(F.checkout_command(c['executable'],c,'b',d/'checkout'),d,120,d/'restore.log',F.ENV)
            checkout=tic()-t
            if rc==0:repo=d/'checkout'
        for j,g in enumerate(G):
            items,p=data[g][b]
            step=(int(b.split('-')[1])+j)%3
            arms={m:arm(b,repo,items,p,m) for m in ARMS[step:]+ARMS[:step]}
            checked=0
            if repo and items:
                try:
                    with tempfile.TemporaryDirectory(dir=D) as audit_dir:
                        checked=six.audit(repo,items,p,Path(audit_dir))['checked']
                except (OSError,ValueError):checked=0
                if checked!=len(items):
                    # A failed integrity check blocks promotion, even with fallback.
                    for r in arms.values():
                        if not r['check']:continue
                        t0=tic()
                        r.update(condition='audit',states={i:'audit' for i in r['check']},order=list(p['keep']),codes={})
                        r['ns']+=tic()-t0
            differences=check_arms(arms)
            rep[g]=dict(arms=arms,checked=checked,discrepancies=differences)
        t=tic()
    return dict(bug=b,checkout_ns=checkout,cleanup_ns=tic()-t,data=rep)

def sanity():
    test=['class T { Unknown value; }','class T { int n=; }','class T {','class T { int n=1_000; }',
          'class T { private String s=";"; }','class T { void f() { if(true) return; } }']
    for level in ('1.5','1.6','1.7','1.8'):
        rows=run_java(level,test)
        assert [verdict([x]) for x in rows]==['retain','reject','reject','reject' if level in ('1.5','1.6') else 'retain','retain','retain'],rows
        assert verdict([rows[1],'uncertain'])=='uncertain'
        assert verdict(['timeout',rows[1]])=='timeout' and verdict([])=='uncertain'
        assert verdict([rows[1],'exception'])=='exception'
    assert old.group(['same','other','same'])==[0,1,0]
    assert not (D/'Item.class').exists()
    print('M0 OK',stamp(),flush=True)
def main():
    bins=caps()
    lock=dict(inputs=INPUT,script=sha(Path(__file__)),plan=REG,tool=JAVA,binaries=bins,decoder='utf-8',
              replay=sha(D/'replay.py'),phase='development',run_id=RID,java='1.8.0_514',
              python=platform.python_version(),nice=os.nice(0),gpu=False)
    data=six.collect()
    for g in G:
        for b,(items,p) in data[g].items():
            assert old.group([tuple(common.norm(t) for t in c['replacements']) for c in items])==p['arms']['lex']['groups']
    if (D/'lock.json').exists():
        prev=read(D/'lock.json');prev.pop('start')
        assert prev==lock
    else:save('lock',dict(start=stamp(),**lock))
    (D/'partial').mkdir(exist_ok=True)
    plans={}
    for b in data[G[0]]:
        k='partial/'+b
        if not (D/(k+'.json')).exists():save(k,one(b,data))
        plans[b]=z=read(D/(k+'.json'))
        assert z['bug']==b
        print(stamp(),b,[z['data'][g]['arms']['all']['condition'] for g in G],flush=True)
    save('plans',plans)
    save('sealed',dict(sealed=stamp(),plans=sha(D/'plans.json'),lock=sha(D/'lock.json')))
    print('M1 OK',stamp())
if __name__=='__main__':{'sanity':sanity,'prepare':main}[sys.argv[1]]()
