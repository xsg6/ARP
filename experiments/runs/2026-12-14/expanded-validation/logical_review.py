"""Evidence supplement. Never consume this file for fitting or selection."""
from shared import *
import javalang,itertools
def tokens(src):
    return [(type(t).__name__,t.value) for t in javalang.tokenizer.tokenize(src)]
def verify(r):
    b=r['defect'];tag=r['source'];cid=r['id']
    if b not in ['Csv-11','Lang-39']:return
    old=tag=='historical';base=POOL if old else NEW
    p=POOL/'candidate-spool' if old else NEW/tag/'spool'
    c=read(p/(cid+'.json'))
    a=c['replacements'];ref=read(base/'references'/(b+'.json'))['replacements']
    if len(a)!=1 or len(ref)!=1:return
    if b=='Lang-39':
        assert tokens(ref[0])==tokens('if (searchList[i] == null || replacementList[i] == null) {continue;}')
        if tokens(a[0]) not in [tokens('if (replacementList[i] == null || searchList[i] == null) '+s) for s in ('continue;','{continue;}')]:return
        folder=X/'annotations'/'logical'/b;folder.mkdir(parents=True,exist_ok=True)
        src=folder/'guards.txt'
        if not src.exists():
            with tempfile.TemporaryDirectory(dir=folder) as t:
                path=Path(t);repo=path/'checkout'
                checked(fs.checkout_command(c['executable'],c,'b',repo),path,folder/'checkout.log')
                source=(repo/c['regions'][0]['file']).read_text().splitlines()
                src.write_text('\n'.join(source[3610:3677]))
        text=src.read_text()
        assert all(s in text for s in ['searchList == null','replacementList == null','searchLength != replacementLength','for (int i = 0; i < searchList.length; i++)'])
        proof='Lang-39 StringUtils.replaceEach lines 3612-3676 return on null arrays and reject unequal lengths before the loop. Both reads are in range. In a single-threaded invocation with stable arrays, the swapped null checks have no side effects and skip exactly the same iterations. Optional braces surround a single continue.'
        table=[(x,y,x or y,y or x) for x,y in itertools.product([True,False],repeat=2)]
        assert r['candidate_probe']['observed']==r['fixed_probe']['observed']=='axc'
    else:
        assert tokens(ref[0])==tokens('final boolean emptyHeader = header == null || header.trim().isEmpty();')
        if tokens(a[0])!=tokens('final boolean emptyHeader = header != null ? header.trim().isEmpty() : true;'):return
        proof='Csv-11 header is a final String local. The ternary and short-circuit disjunction both return true for null without calling trim, and otherwise evaluate exactly the same trim().isEmpty() expression.'
        table=[(null,empty,null or empty,empty if not null else True) for null,empty in itertools.product([True,False],repeat=2)]
    assert all(x==y for _,_,x,y in table)
    return dict(correct=1,basis='guarded_logical_equivalence',reason=proof,truth_table=table,case_sha256=sha(p/(cid+'.json')))
if __name__=='__main__':
    raw=lines(X/'annotations/evidence.jsonl')
    assert len(raw)==148
    for r in raw:
        if r['correct'] is None:
            v=verify(r)
            if v:r.update(v)
    jsonl(X/'annotations/reviewed.jsonl',raw)
    info=dict(total=len(raw),positive=sum(x['correct']==1 for x in raw),negative=sum(x['correct']==0 for x in raw),unknown=sum(x['correct'] is None for x in raw),basis=collections.Counter(x['basis'] for x in raw),utc=now(),type='automated evidence and rule-based equivalence review; no independent human adjudication')
    save(X/'annotations/review.json',info);print(info)
