"""G256: identify overlap with public allocation lists, without loading rankings.
Usage: python -I -B G256_ROSTER.py REGISTRATION.csv OFFICIAL.zip SINGLE_METHOD.txt BASE.jsonl BASE_FINAL.jsonl
The only standard output is aggregate JSON. All sources are fingerprinted.
"""
import sys,re,csv,json,io,hashlib,zipfile
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime
if not __debug__:raise RuntimeError('assertions required')
PINS=(
 '7a4f61c9b336e208818590fb4ca0b8c8c92e378a4036698583878a45b333e794',
 '7ef6249fccf7b87b424ad437918eb1fdfe5d6f1f9d7752f7dad041cea23cd714',
 'e552fa75353025eade5ec4f3c3c917c70f8cfa938be67e489f209e9e3b717a61',
 'bc27f70ac8e071777545b42031e362e884ab0ae311986200266feed61840040e',
 '2eb114fdbae83bf5221579fc65b1ef369a4b571782a10bbc8b516df27986392e')
VERSION='fe986fb7919be62c2a6f611ee16659e849646798'
PRIOR=set("""jfree/jfreechart apache/commons-cli google/closure-compiler apache/commons-codec
apache/commons-collections apache/commons-compress apache/commons-csv google/gson
fasterxml/jackson-core fasterxml/jackson-databind fasterxml/jackson-dataformat-xml
apache/commons-jxpath jhy/jsoup apache/commons-lang apache/commons-math mockito/mockito
jodaorg/joda-time""".split())
def get(file,pin):
    p=Path(file)
    assert p.is_file()and not p.is_symlink()
    b=p.read_bytes()
    assert hashlib.sha256(b).hexdigest()==pin
    return b

def unique(items):
    assert len(dict(items))==len(items)
    return dict(items)

def registered(data):
    table=csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
    assert table.fieldnames==['repository','fix_id','date','stratum']
    records={}
    for t in table:
        assert len(t)==4
        h=t['fix_id'];p=t['repository']
        assert re.fullmatch('[a-z0-9A-Z_.-]+/[a-z0-9A-Z_.-]+',p)
        assert re.fullmatch('[0-9a-f]{40}',h)and h not in records
        assert t['stratum']in ('pending_screen','shared_project')
        records[h]=(p,t['date'],t['stratum']=='shared_project')
    return records

def official(data):
    records={}
    prefix='gitbug-java-'+VERSION+'/data/bugs/'
    with zipfile.ZipFile(io.BytesIO(data))as source:
        for entry in source.infolist():
            if not re.fullmatch(re.escape(prefix)+r'[^/]+\.json',entry.filename):continue
            for line in source.read(entry).splitlines():
                if not line.strip():continue
                t=json.loads(line,object_pairs_hook=unique)
                name=t['repository'];fix=t['commit_hash']
                assert fix not in records
                date=datetime.fromisoformat(t['commit_timestamp'].replace('Z','+00:00')).date().isoformat()
                records[fix]=(name,date,name.casefold()in PRIOR)
    return records

def collect(data,rev):
    # Project only the identifier and an availability bit from a public JSONL.
    proj={}
    for line in data.splitlines():
        if rev:
            t=json.loads(line.decode('utf8'),object_pairs_hook=unique)
            seq=t.pop('generation');ident=t.pop('identifier')
            assert seq is None or type(seq)is list
            value=seq is not None and len(seq)>0
        else:
            t=json.loads(line,object_pairs_hook=unique)
            ident=t['identifier']
            assert t['generation']is None or type(t['generation'])is list
            value=bool(t['generation'])
        assert type(ident)is str and ident not in proj
        proj[ident]=value
    return proj

def align(records,names,rev=False):
    """Either a bijection onto the requested subset or no usable mapping."""
    folded={v.casefold()for v in names}
    if len(folded)!=len(names):return None
    if len({v[0]for v in records.values()})!=len({v[0].casefold()for v in records.values()}):return None
    result={}
    if not rev:
        by_label={}
        for h,(repo,_,_)in records.items():
            label=repo.replace('/','-')+'-'+h[:12]
            if label.casefold()in by_label:return None
            by_label[label.casefold()]=(h,label)
        for v in names:
            if v.casefold()not in by_label:return None
            h,label=by_label[v.casefold()]
            result[v]=(h,label==v)
    else:
        # Construct each abbreviation independently and reject any collision.
        pairs=[(q[0].replace('/','-').lower(),h[:12])for h,q in records.items()]
        if len(set(pairs))!=len(pairs):return None
        for v in sorted(names):
            repo,_,short=v.rpartition('-')
            if not re.fullmatch('[a-f0-9]{12}',short):return None
            hit=[h for h,(p,_,_)in records.items()if h.startswith(short)and '-'.join(p.split('/')).lower()==repo.lower()]
            if len(hit)!=1:return None
            h=hit[0]
            result[v]=(h,'-'.join(records[h][0].split('/'))==repo)
    assert len(result)==len({v[0]for v in result.values()})==len(names)
    return result

def metrics(ids,source,rev):
    projects=[source[h][0].casefold()for h in ids]
    if rev:
        counts=sorted(projects.count(k)for k in set(projects))
    else:counts=sorted(Counter(projects).values())
    return dict(records=len(projects),projects=len(counts),singletons=counts.count(1),largest=counts[-1]if counts else 0,
                largest_pct=round(100*max(counts)/len(projects),5)if counts else None)

def profile(source,exclude,rev):
    score={}
    for part in ['all','shared','unshared']:
        if rev:
            selected=set()
            cohorts=defaultdict(set)
            blocked=set()
            for h,(p,date,s)in source.items():
                if h in exclude:blocked.add(p.casefold())
                if part=='all'or (part=='shared')==s:
                    selected.add(h);cohorts[p.casefold()].add(h)
            seen=set();familiar=set();new=set()
            for p,group in cohorts.items():
                if p in blocked:
                    for h in group:
                        (seen if h in exclude else familiar).add(h)
                else:new.update(group)
        else:
            selected={h for h,r in source.items()if part=='all'or r[2]==(part=='shared')}
            seen=selected&exclude
            projects={source[h][0].casefold()for h in exclude}
            new={h for h in selected if source[h][0].casefold()not in projects}
            familiar=selected-seen-new
        assert not (seen&familiar or seen&new or familiar&new)and (seen|familiar|new)==selected
        groups=dict(initial=selected,exposed=seen,same_project=familiar,new_project=new,unseen_fix=familiar|new)
        score[part]={tag:metrics(v,source,rev)for tag,v in groups.items()}
        row=score[part]
        assert row['new_project']['projects']+row['exposed']['projects']==row['initial']['projects']
        assert row['new_project']['projects']+row['same_project']['projects']==row['unseen_fix']['projects']
    for tag,x in score['all'].items():
        for key in ('records','projects','singletons'):
            assert x[key]==score['shared'][tag][key]+score['unshared'][tag][key]
    return score


def demo():
    r={'a'*40:('m/T','2023-01-01',False),'b'*40:('m/T','2023-02-01',False),
       'c'*40:('a-s/m-n','2023-03-01',False),'d'*40:('jhy/jsoup','2023-04-01',True)}
    names={'m-t-'+'a'*12,'a-s-m-n-'+'c'*12}
    for rev in (False,True):
        m=align(r,names,rev)
        assert set(m.values())=={('a'*40,False),('c'*40,True)}
        assert align(r,names|{'M-T-'+'a'*12},rev)is None
        assert align(r,names|{'f-g-'+'e'*12},rev)is None
        assert align(dict(r,**{'a'*12+'b'*28:r['a'*40]}),names,rev)is None
        assert align(dict(r,**{'a'*12+'c'*28:('M/t','',False)}),names,rev)is None
        assert collect(b'{"identifier":"e","generation":[]}\n{"identifier":"g","generation":[0]}\n',rev)=={'e':False,'g':True}
        q=profile(r,{'a'*40},rev)
        assert q['all']['unseen_fix']['records']==3
        assert q['unshared']['same_project']['records']==1
        assert q['unshared']['new_project']['records']==1
        assert profile(r,set(r),rev)['all']['new_project']['largest_pct']is None
        assert profile(r,set(),rev)['shared']['new_project']['projects']==1
    for mask in range(16):
        used={v for i,v in enumerate(r)if (mask>>i)&1}
        assert profile(r,used,True)==profile(r,used,False)
    return True

def run(paths):
    assert demo()
    first,zipdata,roster,base,final=[get(f,k)for f,k in zip(paths,PINS,strict=True)]
    one=registered(first);two=official(zipdata)
    assert len(one)==199 and one==two
    assert sum(v[2]for v in one.values())==29
    primary=roster.decode('utf-8').splitlines()
    assert len(primary)==len(set(primary))==90
    assert all(re.fullmatch('[a-zA-Z0-9_.-]+-[a-f0-9]{12}',v)for v in primary)
    p=set(primary)
    a=collect(base,False);b=collect(final,True)
    assert a==b and p<=set(a)
    assert sum(a[k]for k in p)==85
    extra={k for k,v in a.items()if k not in p and v}
    assert len(extra)==5
    sets=[p,p|extra]
    pairs=[]
    for j,names in enumerate(sets):
        t=align(one,names,False)
        u=align(two,names,True)
        assert t==u
        if t is None:
            return dict(verified=False,step=j+1,requested=len(names),
                   matched_alone=sum(align(one,{k})is not None for k in names))
        pairs.append(t)
    for k in p:assert pairs[0][k]==pairs[1][k]
    report={}
    for tag,m in zip(('assigned','including_metadata'),pairs,strict=True):
        excluded={s[0]for s in m.values()}
        z=profile(one,excluded,False)
        assert z==profile(two,excluded,True)
        report[tag]=dict(counts=z,same_case=sum(s[1]for s in m.values()),unique=len(m))
    assert report['assigned']['counts']['shared']['exposed']['records']==14
    return dict(verified=True,registry=len(one),views=report)

if __name__=='__main__':
    try:
        out=run(sys.argv[1:])
        print(json.dumps(out,sort_keys=True,separators=(',',':')))
    except Exception as e:
        t=e.__traceback__
        while t.tb_next:t=t.tb_next
        print('stopped',type(e).__name__,t.tb_lineno,file=sys.stderr)
        raise SystemExit(1)
