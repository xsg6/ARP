"""Match fitting-only public hunks to visible buggy coordinates. No outcome inputs."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse,csv,json,re,subprocess
from external import D,archive,hash256
from fit_scope import scope
from patch_locations import locate,path

REV='a83e47921152721569cb95d6d7b91c4be277d940'
PLAN='1a7abe4ce6bbdd7bc90cb090d3b083d22db85b0dc2895216b560e7781b92341b'
SIZES={'ComPass':414,'Poracle':27,'Shibboleth':342}
KINDS=('old_hunk','deletions')
CATS=('no_coordinates','unlocated','reference_uncertain','different',
      'empty_block','full','partial','invisible')

def require(v):
    if not v:raise ValueError('input or format check failed')

def inputs():
    require(__debug__ and hash256((D/'FIT_CONTEXT_PLAN.md').read_bytes())==PLAN)
    pins=json.loads((D/'fit-edits-pin.json').read_bytes())
    for name in ('fit-edits.local','fit_scope.py','external.py','patch_locations.py'):
        require(hash256((D/name).read_bytes())==pins[name])
    fit=scope()
    rows=json.loads((D/'fit-edits.local').read_bytes())
    require(len(fit)==158 and Counter(row[0] for row in rows)==SIZES)
    keep={(s,i):b for s,i,b,*_ in rows}
    require(len(keep)==783 and set(keep.values())<=fit)
    patches={k:None for k in keep if k[0]=='ComPass'}
    p,pr=archive('poracle.local','Poracle')
    s,sr=archive('shib.local','Shibboleth')
    i=-1
    for f in sorted(p.namelist()):
        if not re.fullmatch(re.escape(pr)+r'configs/[^/]+\.json',f):continue
        u=json.loads(p.read(f))
        if u['tool'].casefold()=='developer':continue
        i+=1
        k=('Poracle',i)
        if k in keep:
            require(keep[k]==u['project']+'-'+str(int(u['bug_id'])))
            patches[k]=p.read(pr+'patches/'+u['ID'])
    for f in ('info.csv','info-ext.csv'):
        for t in csv.reader(s.read(sr+'Data Set/'+f).decode().splitlines()):
            i+=1
            k=('Shibboleth',i)
            if k in keep:
                require(keep[k]==t[1]+'-'+str(int(t[2])))
                patches[k]=s.read(sr+'Data Set/'+t[4].removeprefix('./'))
    require(patches.keys()==keep.keys())
    return [(s,i,b,patches[s,i]) for (s,i),b in keep.items()]

def getrefs(repo,records):
    bugs=sorted({b for s,i,b,raw in records if raw is not None})
    names=[]
    for b in bugs:
        require(re.fullmatch('[A-Za-z0-9]+-[1-9][0-9]*',b))
        p,k=b.split('-')
        names.append(f'{REV}:framework/projects/{p}/patches/{k}.src.patch')
    cmd=['git','--git-dir='+str(repo),'cat-file','--batch']
    data=subprocess.check_output(cmd,input=('\n'.join(names)+'\n').encode())
    refs={}
    for b in bugs:
        header,_,data=data.partition(b'\n')
        key,kind,size=header.split()
        require(kind==b'blob')
        n=int(size)
        refs[b],data=data[:n],data[n:]
        require(data.startswith(b'\n'))
        data=data[1:]
    require(not data)
    return refs

def ranges(blob,buggy):
    lines=blob.replace(b'\r\n',b'\n').split(b'\n')
    current=None
    segments=[]; targets=defaultdict(set); i=0
    while i<len(lines):
        line=lines[i];i+=1
        if line.startswith(b'--- '):
            require(i<len(lines) and lines[i].startswith(b'+++ '))
            name=lines[i] if buggy else line;i+=1
            if b'/dev/null' in name:current=None
            else:
                current=path(name)
                targets[current].add(name.split()[1])
        elif line.startswith(b'@@ '):
            spec=re.match(rb'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',line)
            require(spec)
            x,left,y,right=map(int,spec.groups(b'1'))
            pos=y if buggy else x
            vals=[]
            while left or right:
                require(i<len(lines))
                op=lines[i][:1]; v=lines[i][1:];i+=1
                if op==b'\\':continue
                require(op in (b'+',b'-',b' '))
                left-=op!=b'+';right-=op!=b'-'
                require(min(left,right)>=0)
                if op!=(b'-' if buggy else b'+'):vals.append(v)
            if current is not None:segments.append((current,pos,tuple(vals)))
    require(segments and all(len(v)==1 for v in targets.values()))
    return segments

def build(blob):
    result={}
    for k,n,lines in ranges(blob,True):
        for j,v in enumerate(lines,n):
            require(result.setdefault((k,j),v)==v)
    return result

def grade(blocks,ref):
    n=known=bad=0
    for name,start,vals in blocks:
        for j,v in enumerate(vals,start):
            n+=1
            if (name,j) in ref:
                known+=1
                bad+=v!=ref[name,j]
    cat=('different' if bad else 'empty_block' if any(not a[2] for a in blocks)
         else 'full' if known==n else 'partial' if known else 'invisible')
    return (cat,n,known,bad)

def classify(blob,reference):
    skip=lambda name:((name,0,0,0),)*2
    if blob is None:return skip('no_coordinates')
    try:
        edits=locate(blob)
        blocks=ranges(blob,False)
    except ValueError:return skip('unlocated')
    try:ref=build(reference)
    except ValueError:return skip('reference_uncertain')
    return grade(blocks,ref),grade([(f,j,x) for f,j,x,y in edits],ref)

def result(records,refs):
    groups=defaultdict(dict)
    for s,i,b,raw in records:
        groups[s][i]=(b,classify(raw,refs.get(b)))
    out={}
    for source,rows in groups.items():
        out[source]={'rows':len(rows),'defects':len({b for b,v in rows.values()})}
        for j,name in enumerate(KINDS):
            z=[(b,v[j]) for b,v in rows.values()]
            counts={k:sum(t[0]==k for b,t in z) for k in CATS}
            require(sum(counts.values())==SIZES[source])
            out[source][name]=dict(counts=counts,
                defects_by_class={k:len({b for b,t in z if t[0]==k}) for k in CATS},
                queried_lines=sum(t[1] for b,t in z),visible_lines=sum(t[2] for b,t in z),
                different_lines=sum(t[3] for b,t in z))
    pins={f:hash256((D/f).read_bytes()) for f in ('fit_context.py','FIT_CONTEXT_PLAN.md',
          'fit-edits-pin.json','patch_locations.py','external.py','fit_scope.py')}
    return dict(defects4j=REV,inputs=pins,public_rows=len(records),assigned_fit_defects=158,
                represented_defects=len({b for _,_,b,_ in records}),reference_defects=len(refs),
                reference_manifest_sha256=hash256(json.dumps(sorted((k,hash256(v))
                    for k,v in refs.items()),separators=(',',':')).encode()),
                groups=out,new_labels=0,independent_additions=0),groups

def args():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--git-dir',type=Path,required=True)
    return p.parse_args()

if __name__=='__main__':
    config=args()
    records=inputs()
    summary,_=result(records,getrefs(config.git_dir,records))
    print(json.dumps(summary,sort_keys=True,indent=2))
