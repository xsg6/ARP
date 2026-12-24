"""After the registered check only: describe disagreements without changing any class."""
from collections import Counter
import json
import fit_context as f
from fit_context_check import archive_inputs,decode,lookup

def main():
    config=f.args()
    rows=f.inputs()
    originals=f.getrefs(config.git_dir,rows)
    summary,groups=f.result(rows,originals)
    assert summary==json.loads((f.D/'fit-context.json').read_bytes())
    assert f.hash256((f.D/'fit-context.json').read_bytes())==json.loads(
        (f.D/'fit-context-check.json').read_bytes())['inputs']['fit-context.json']
    selected=[(s,i,b,raw) for s,i,b,raw in rows if groups[s][i][1][0][0]=='different']
    defects={b for _,_,b,_ in selected}
    reference=archive_inputs(config.git_dir,sorted(defects)) if defects else {}
    counts=Counter()
    for s,i,b,raw in selected:
        data=lookup(decode(reference[b],2))
        diffs=[(value,data[p,y]) for p,start,lines in decode(raw,1)
            for y,value in enumerate(lines,start) if (p,y) in data and data[p,y]!=value]
        assert len(diffs)==groups[s][i][1][0][3]
        for a,b0 in diffs:
            counts['same_after_whitespace_split' if a.split()==b0.split()
                   else 'distinct_after_whitespace_split']+=1
    print(json.dumps(dict(post_hoc=True,rows=len(selected),defects=len(defects),
        lines=counts,changed_classifications=0,program=f.hash256((f.D/'fit_context_diagnostic.py').read_bytes())),
        indent=2,sort_keys=True))

if __name__=='__main__':
    assert __debug__
    main()
