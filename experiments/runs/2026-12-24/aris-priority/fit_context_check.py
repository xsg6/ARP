"""Alternative extraction via git archive, independent range decoding and row joins."""
import io,json,re,subprocess,tarfile
from collections import Counter
import fit_context as f
from patch_location_check import second

def archive_inputs(folder,bugs):
    names={f'framework/projects/{b.split("-")[0]}/patches/{b.split("-")[1]}.src.patch':b
           for b in bugs}
    payload=subprocess.check_output(['git','-c','core.autocrlf=false','--git-dir='+str(folder),'archive','--format=tar',
                                     f.REV,'--',*names.keys()])
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        return {b:archive.extractfile(path).read() for path,b in names.items()}

def decode(blob,index):
    """Read complete unified ranges on the specified side, without editing a file."""
    blob=blob.replace(b'\r\n',b'\n')
    headers=list(re.finditer(rb'^--- ([^\n]+)\n\+\+\+ ([^\n]+)\n',blob,re.M))
    items=[];paths={}
    for k,head in enumerate(headers):
        name=head.group(index).split()[0]
        if name==b'/dev/null':continue
        suffix=re.search(rb'/(?:com|org)/[a-zA-Z0-9_.$/-]+\.java$',name)[0]
        assert paths.setdefault(suffix,name)==name
        part=blob[head.end():headers[k+1].start() if k+1<len(headers) else len(blob)]
        for chunk in re.split(rb'^@@ ',part,flags=re.M)[1:]:
            spec,body=chunk.split(b'\n',1)
            start=spec.split()[index-1][1:].split(b',')
            count=int(start[1]) if len(start)>1 else 1
            allowed=(b' -' if index==1 else b' +')
            values=[ln[1:] for ln in body.split(b'\n') if ln and ln[0] in allowed][:count]
            assert len(values)==count
            items.append((suffix,int(start[0]),tuple(values)))
    assert items
    return items

def lookup(ranges):
    x={}
    for name,start,text in ranges:
        for y,line in enumerate(text,start):
            assert x.setdefault((name,y),line)==line
    return x

def compare(asks,known):
    queries=[((name,line),v) for name,i,ln in asks for line,v in enumerate(ln,i)]
    observed=[value==known[k] for k,value in queries if k in known]
    if False in observed:kind='different'
    elif min(len(v) for _,_,v in asks)==0:kind='empty_block'
    elif not observed:kind='invisible'
    elif len(observed)<len(queries):kind='partial'
    else:kind='full'
    return kind,len(queries),len(observed),observed.count(False)

def main():
    config=f.args()
    records=f.inputs()
    old=f.getrefs(config.git_dir,records)
    new=archive_inputs(config.git_dir,old)
    assert old==new
    summary,groups=f.result(records,old)
    assert json.loads((f.D/'fit-context.json').read_bytes())==summary
    lookup_refs={b:lookup(decode(raw,2)) for b,raw in new.items()}
    assert all(lookup_refs[b]==f.build(data) for b,data in new.items())
    counts=Counter();defects={};all_blocks={};exposed=Counter()
    for source,i,bug,blob in records:
        source_bug,rec=groups[source][i]
        assert source_bug==bug
        if rec[0][0]=='no_coordinates':
            assert blob is None and source=='ComPass'
        elif rec[0][0]=='unlocated':
            try:f.locate(blob)
            except ValueError:pass
            else:raise AssertionError('unexplained exclusion')
        else:
            assert blob is not None
            blocks=decode(blob,1)
            assert blocks==f.ranges(blob,False)
            runs=second(blob)
            assert runs==f.locate(blob)
            deleted=[item[:3] for item in runs]
            a=lookup_refs[bug]
            assert (compare(blocks,a),compare(deleted,a))==rec
            exposed.update([source])
            all_blocks.setdefault(bug,0)
            all_blocks[bug]+=len(blocks)
        for which,measure in zip(f.KINDS,rec):
            name=which+'_'+measure[0]
            counts[name]+=1
            defects.setdefault(name,set()).add(bug)
    assert all(sum(v for k,v in counts.items() if k.startswith(m+'_'))==783 for m in f.KINDS)
    return dict(inputs={name:f.hash256((f.D/name).read_bytes()) for name in
        ('fit_context_check.py','patch_location_check.py','fit-context.json')},
        verified_records=len(records),parsed_rows=exposed,checked_source_hunks=sum(all_blocks.values()),
        reference_files_verified=len(new),represented_after_location=len(all_blocks),
        records_by_class=counts,distinct_defects_by_class={k:len(v) for k,v in defects.items()},
        differing_defects_overlap=len(defects.get('old_hunk_different',set())&
                                       defects.get('deletions_different',set())),
        mismatches_between_implementations=0)

if __name__=='__main__':
    assert __debug__
    print(json.dumps(main(),sort_keys=True,indent=2))
