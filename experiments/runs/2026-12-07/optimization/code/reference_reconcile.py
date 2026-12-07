"""Reuse verified auxiliary encodings and fill only the missing reference IDs."""
import argparse,json,hashlib
from pathlib import Path
import numpy as np

def read(path):return [json.loads(s) for s in path.read_text().splitlines()]
def sha(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
def run(args):
    old_rows=read(args.old_manifest);new_rows=read(args.new_manifest)
    old={r['id']:r for r in old_rows}
    for row in new_rows:
        if row['id'] in old:
            for name in ('patch','original','buggy_context','patched_context'):
                assert row[name]==old[row['id']][name]
    if args.mode=='prepare':
        missing=[r for r in new_rows if r['id'] not in old]
        args.output.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in missing))
        print('Missing verified references',len(missing));return
    first=np.load(args.first);second=np.load(args.second)
    lookup={str(i):(cache,j) for cache in (first,second) for j,i in enumerate(cache['ids'])}
    assert first['widths'].tolist()==second['widths'].tolist()
    assert set(lookup)=={r['id'] for r in new_rows}
    ordered=[lookup[r['id']] for r in new_rows]
    arrays={name:np.stack([cache[name][i] for cache,i in ordered]) for name in ('diff','prefix','seconds','edit_seconds')}
    arrays['decoder_seconds']=np.stack([cache['decoder_seconds'][:,i] for cache,i in ordered],axis=1)
    with args.output.with_suffix('.partial').open('wb') as stream:
        np.savez(stream,ids=np.asarray([r['id'] for r in new_rows]),widths=first['widths'],**arrays)
    args.output.with_suffix('.partial').replace(args.output)
    args.output.with_suffix('.npz.json').write_text(json.dumps(dict(manifest_sha256=sha(args.new_manifest),
        source_cache_sha256={str(p):sha(p) for p in (args.first,args.second)},rows=len(new_rows),
        scope='Byte-identical feature inputs reused; only source newline normalization provenance amended'),indent=2)+'\n')
    print('Merged',len(new_rows),'verified reference/canary records')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('prepare','merge'))
    for name in ('old_manifest','new_manifest','output'):p.add_argument(name,type=Path)
    p.add_argument('--first',type=Path);p.add_argument('--second',type=Path);run(p.parse_args())
