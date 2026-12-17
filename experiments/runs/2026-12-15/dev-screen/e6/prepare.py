"""E6. Server-only source reconstruction. Never persist text, lexemes or source fingerprints."""
from pathlib import Path
from time import perf_counter_ns as tic
import os,sys,collections,json,hashlib,re,tempfile,platform
from itertools import combinations
D=Path(__file__).resolve().parent
E=D.parent/'e5'
sys.path.insert(0,str(E))
import repeat as old
from repeat import read,sha,stamp,group,GEN,G,X,S,convert
import common,javalang
F=common.fullsuite()
REG='172f60eb719f28aa2f0452332b9e31a9bd56a6973cb201524ce5b02299e34796'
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
 "e5/deepseek_plans.json": "20f9cace8d399d99448808d7f00746d3d471e913a430ac8924a66dc5bde086b9"
}
RID='run_20261218_7384e290'
def save(k,data):
    path=D/(k+'.json')
    assert not path.exists()
    tmp=path.with_suffix('.pending')
    tmp.write_text(json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(',',':'))+'\n')
    tmp.replace(path)

def lexical(text):
    if re.search(r'\\u',text) or any(ord(c)<32 and c not in '\r\n\t' for c in text):
        return 'escape_or_control',None
    if '\r' in text.replace('\r\n','') or '\ufeff' in text:
        return 'line_or_bom',None
    try:
        tokens=list(javalang.tokenizer.tokenize(text))
        javalang.parser.Parser(tokens).parse()
        starts=[0]+[m.end() for m in re.finditer('\n',text)]
        seq=[];end=0
        for t in tokens:
            line,col=t.position
            i=starts[line-1]+col-1
            raw=t.value
            if i<end or not raw or text[i:i+len(raw)]!=raw:return 'offset',None
            gap=text[end:i]
            # Preserve the full trivia whenever comments are present.
            if gap.strip(' \t\r\n'):sep=('trivia',gap)
            else:
                sep=('ws',re.sub('[ \t]','',gap))
                if seq and isinstance(t,javalang.tokenizer.Operator) and seq[-1][0]=='Operator':
                    sep+= (bool(gap),)
            seq.append((type(t).__name__,raw,sep))
            end=i+len(raw)
        tail=text[end:]
        return 'ok',(tuple(seq),tail if tail.strip(' \r\n\t') else re.sub('[ \t]','',tail))
    except (javalang.parser.JavaSyntaxError,javalang.tokenizer.LexerError,IndexError,
            TypeError,ValueError,RecursionError,StopIteration,AttributeError):
        return 'parse',None
def render(base,item):
    edits=collections.defaultdict(list)
    for r,new in zip(item['regions'],item['replacements'],strict=True):
        edits[r['file']].append((r,new))
    out=[]
    assert edits and set(edits)==set(base)
    for path,pairs in sorted(edits.items()):
        enc,lines=base[path]
        if enc!='utf-8':raise ValueError('encoding')
        lines=lines.copy()
        end=len(lines)
        for r,new in sorted(pairs,key=lambda z:(z[0]['start'],z[0]['stop']),reverse=True):
            start,last=r['start'],r['stop']
            if not 0<=start<=last<=end or '\n'.join(x.rstrip('\r\n') for x in lines[start:last])!=r['original']:
                raise ValueError('position')
            newline='\r\n' if lines and lines[min(start,len(lines)-1)].endswith('\r\n') else '\n'
            lines[start:last]=[x+newline for x in new.splitlines()]
            end=start
        out.append((path,''.join(lines)))
    return tuple(out)
def readbase(repo,items):
    base={}
    for name in sorted(set(r['file'] for c in items for r in c['regions'])):
        _,enc,lines=F.source_file(repo,name)
        base[name]=enc,lines
    return base

def build(items,p,arm,repo,reason):
    begin=tic()
    n=len(items)
    win=p['arms']['win']['groups']
    keys=win if arm=='guard' else [0]*n
    freq=collections.Counter(keys[i] for i in p['keep'])
    todo=[i for i in p['keep'] if freq[keys[i]]>1]
    states=['static']*n
    for i in p['keep']:states[i]='singleton'
    sizes=dict(read_ns=0,render_ns=0,parse_ns=0)
    bins=collections.defaultdict(list)
    chosen=[(i,) for i in range(n)]
    if todo and repo is None:
        for i in todo:states[i]=reason
    elif todo:
        t=tic()
        try:base=readbase(repo,items)
        except (OSError,ValueError):base=None
        sizes['read_ns']=tic()-t
        t=tic()
        for i in todo:
            if base is None:
                states[i]='read_error'
                continue
            try:docs=render(base,items[i])
            except ValueError as err:
                states[i]=str(err)
                continue
            k=tuple((path,re.sub('[ \t]','',text)) for path,text in docs)
            bins[(keys[i],k)].append((i,docs))
            states[i]='different_text'
        sizes['render_ns']=tic()-t
        t=tic()
        for (key,k),pairs in bins.items():
            if len(pairs)<2:continue
            for i,docs in pairs:
                full=[]
                for path,src in docs:
                    result,v=lexical(src)
                    states[i]=result
                    if result!='ok':break
                    full.append((path,v))
                else:chosen[i]=('match',key,tuple(full))
        sizes['parse_ns']=tic()-t
    groups=group(chosen)
    ns=tic()-begin
    return dict(groups=groups,reason=states,needs_source=bool(todo),compute_ns=ns,**sizes)

def audit(repo,items,p,copy):
    # Offline: check actual bytes using the same verifier as the original validation.
    base=readbase(repo,items)
    for name,(enc,lines) in base.items():
        path=(copy/name).resolve()
        assert path.is_relative_to(copy.resolve())
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(''.join(lines).encode(enc))
    repo=copy
    raw={}
    for i,item in enumerate(items):
        try:docs=render(base,item)
        except ValueError:continue
        changes=F.apply_edits(repo,item)
        try:
            seen=tuple((path.relative_to(repo).as_posix(),new.decode('utf-8')) for path,orig,new in changes)
            assert seen==docs
        finally:
            for path,orig,new in changes:path.write_bytes(orig)
        raw[i]=docs
    pairs=[]
    for i,j in combinations(p['keep'],2):
        if p['arms']['win']['groups'][i]!=p['arms']['win']['groups'][j]:continue
        if i not in raw or j not in raw:why='unsupported'
        elif raw[i]==raw[j]:why='identical'
        elif [(k,re.sub('[ \t]','',s)) for k,s in raw[i]]==[(k,re.sub('[ \t]','',s)) for k,s in raw[j]]:why='horizontal_bucket'
        elif [(k,re.sub(r'\s','',s)) for k,s in raw[i]]==[(k,re.sub(r'\s','',s)) for k,s in raw[j]]:why='line_or_whitespace'
        else:why='content'
        pairs.append([i,j,why])
    return dict(checked=len(raw),pairs=pairs)
def collect():
    data={}
    dev=read(D.parent/'e1/lock.json')
    assert dev['input_hash']==read(D.parent/'d10/lock.json')['input_hash']
    for g,count in zip(G,(1509,1264)):
        raw=old.load_scores(g)
        frozen=read(E/(g+'_plans.json'))
        cheap=read(D.parent/'e2'/(g+'_plans.json'))
        rows=dict(old.frozen_rows(g,raw))
        assert len(rows)==70 and set(rows)==set(frozen) and sum(map(len,rows.values()))==count
        data[g]={}
        for b,items in rows.items():
            p=frozen[b]
            x=cheap[b.split('-')[0]]['choices'][b]['cheap']
            assert x['keep']==p['keep'] and raw[b]['light']['order']==p['order']
            assert x['prep']+x['extra_ns']/1e9==p['arms']['cheap']['prep']
            assert all(F.digest(json.dumps([b,c['replacements']],ensure_ascii=True))==c['id'] for c in items)
            assert group([tuple(convert(c)['window']) for c in items])==p['arms']['win']['groups']
            assert group([tuple(c['replacements']) for c in items])==p['exact']
            data[g][b]=items,p
    return data
def one(b,data):
    checkout_ns=0
    root=None
    reason='no_source'
    z={}
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        d=Path(tmp)
        if any(len(data[g][b][1]['keep'])>=2 for g in G):
            c=read(common.NEW/'roster'/(b+'.json'))
            assert c['project']+'-'+str(c['bug'])==b and c['project'] in old.P
            assert Path(c['executable']).resolve().is_relative_to(common.HOME.resolve())
            for g in G:
                assert all(it['regions']==c['regions'] for it in data[g][b][0])
            t=tic()
            rc,_=F.timed(F.checkout_command(c['executable'],c,'b',d/'checkout'),d,120,d/'source.log',F.ENV)
            checkout_ns=tic()-t
            if rc==0:root=d/'checkout'
            else:reason='checkout_error'
        for j,g in enumerate(G):
            items,p=data[g][b]
            arms={}
            for m in (('guard','direct') if (int(b.split('-')[1])+j)%2 else ('direct','guard')):
                arms[m]=build(items,p,m,root,reason)
            a=arms['guard'];u=arms['direct'];w=p['arms']['win']['groups']
            cross=dict(checked=0,pairs=[])
            if root and items:
                try:
                    if any('read_error' in x['reason'] for x in arms.values()):raise OSError
                    cross=audit(root,items,p,d/('audit-'+g))
                except (OSError,ValueError):
                    cross['read_error']=True
                    for x in arms.values():
                        x['groups']=list(range(len(items)))
                        for i in p['keep']:x['reason'][i]='read_error'
            assert a['groups']==group(list(zip(w,u['groups'])))
            z[g]=dict(arms=arms,audit=cross)
        t=tic()
    cleanup_ns=tic()-t
    return dict(bug=b,checkout_ns=checkout_ns,cleanup_ns=cleanup_ns,source_ok=root is not None,data=z)

def m1():
    assert __debug__ and os.nice(0)>=10 and not os.environ['CUDA_VISIBLE_DEVICES']
    assert not (D/'sealed.json').exists()
    assert sha(D/'PLAN.md')==REG and javalang.__version__=='0.13.0'
    for k,h in INPUT.items():
        if not k.endswith('_events.json'):assert sha(D.parent/k)==h
    for k,h in read(E/'run.json')['preprocessing'].items():assert sha(S/k)==h
    parts={Path(k).name:common.HOME/k for k in read(X/'freeze.json')['files']
           if Path(k).name in ('full_suite.py','public_pilot.py')}
    assert parts['full_suite.py'].resolve()==Path(F.__file__).resolve()
    assert sha(parts['full_suite.py'])=='4fca440255c456c1861204a64e78598572fd8783cf178ee6a8636679c5349c08'
    assert sha(parts['public_pilot.py'])=='47d9e6acb3eb9e9adf1343f15fcb12caa444579a616fd25e5e4f488c2ae1e500'
    lock=dict(inputs=INPUT,plan=REG,script=sha(Path(__file__)),run_id=RID,python=platform.python_version(),
              evaluator=sha(Path(F.__file__)),replay=sha(D/'replay.py'),
              javalang=javalang.__version__,phase='development',gpu=False,nice=os.nice(0))
    data=collect()
    if (D/'lock.json').exists():
        prev=read(D/'lock.json')
        prev.pop('start')
        assert prev==lock
    else:save('lock',dict(start=stamp(),**lock))
    (D/'partial').mkdir(exist_ok=True)
    out={}
    for b in data[G[0]]:
        k='partial/'+b
        if not (D/(k+'.json')).exists():save(k,one(b,data))
        out[b]=read(D/(k+'.json'))
        assert out[b]['bug']==b
        print(stamp(),b,out[b]['source_ok'],out[b]['checkout_ns'],flush=True)
    save('membership',out)
    save('sealed',dict(sealed=stamp(),lock=sha(D/'lock.json'),membership=sha(D/'membership.json')))
    print('M1 OK',stamp())

def sanity():
    assert __debug__
    old.sanity()
    def cl(body):return 'class T {\n'+body+'\n}\n'
    def key(s):
        r,k=lexical(cl(s))
        assert r=='ok',r
        return k
    assert key('int a = 1;')==key('    int a=1;')
    for x,y in [('String s="a b";','String s="ab";'),('int a; // x y','int a; // xy'),
                ('int a=1;','int a=\n1;'),('int a=1;','int aa=1;'),
                ('int x=5- -2;','int x=5+ +2;'),('int a;/*a*/','int a;/*b*/')]:
        assert key(x)!=key(y)
    assert lexical(cl('int ;'))[1] is None
    assert lexical(cl('int a=1; // '+chr(92)+'u000a'))[1] is None
    assert lexical(cl('int a=1; //'+chr(0)))[1] is None
    assert lexical(cl('int a = 4 > > 2;'))!=lexical(cl('int a = 4 >> 2;'))
    print('E6 M0 OK',stamp())
if __name__=='__main__':{'sanity':sanity,'prepare':m1}[sys.argv[1]]()
