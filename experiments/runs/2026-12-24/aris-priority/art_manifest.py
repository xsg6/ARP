"""The Art of Repair v1. Static analysis only, without running the package or opening output files."""
import argparse,ast,hashlib,json,re,zipfile
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SHA='dd556c1d3bdc55fd12405291e1d3370c47fbf88be0f6cf785617b8675d92d39b'
MD5='8c4129ac02624816f931ad57dd4f8be4'
DEV='0442a8fc82006e83b0e5b1e9cc72f3567d7544784e9d5c128d12dca9295713eb'
PROMPTS='10fb2be5ddee006ca8b79315dcba7a0368d023679b4d2f91ef7b7e7ddea54406'
BASE='The Art of Repair/'
GEN='inference_and_validation_src/fmft_generate_patch.py'
TEMPLATE='inference_and_validation_src/prompter.py'
SUB='benchmarks/defects4j_subset.txt'
BENCH='benchmarks/defects4j.json'
SH=['inference_scripts/model_inferencing_adjustable_FULL_d4j_'+x+'big.sh' for x in ('','lora_')]
ALLOW=[GEN,TEMPLATE,SUB,BENCH,'requirements.txt','LICENSE',*SH]
sha=lambda b:hashlib.sha256(b).hexdigest()

def args():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path,default=ROOT/'art-package.local')
    p.add_argument('--dev',type=Path,default=ROOT.parent/'dev-screen-20261215/e27/sealed.json')
    return p.parse_args()

def inputs(cfg):
    assert cfg.archive.stat().st_size==211894663
    with cfg.archive.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
    with zipfile.ZipFile(cfg.archive) as z:
        names=z.namelist()
        assert all(names.count(BASE+k)==1 and z.getinfo(BASE+k).file_size<2500000 for k in ALLOW)
        data={k:z.read(BASE+k) for k in ALLOW}
    blob=cfg.dev.read_bytes()
    assert sha(blob)==DEV
    dev=set(json.loads(blob)['metadata'])
    assert len(dev)==70
    return data,names,dev

def identifiers(raw):
    # Read keys under the data object, skipping nested values without decoding them.
    stack=[];keys=[];inside=False
    for match in re.finditer(rb'"(?:[^"\\]|\\.)*"|[{}\[\]]',raw):
        t=match[0]
        if t in (b'{',b'['):
            stack.append(t)
        elif t in (b'}',b']'):
            opening=stack.pop()
            assert opening==(b'{' if t==b'}' else b'[')
            if len(stack)==1:inside=False
        elif len(stack)==1 and t==b'"data"':inside=True
        elif inside and len(stack)==2:
            assert re.fullmatch(rb'"[A-Za-z]+-[1-9][0-9]*"',t)
            keys.append(t[1:-1].decode('ascii'))
    assert not stack and keys and len(keys)==len(set(keys))
    return set(keys)

def schedule(raw,names):
    text='\n'.join(l for l in raw.decode().splitlines() if not l.strip().startswith('#'))
    assert 'BENCH="defects4j"' in text and 'INPUT="../benchmarks/$'+'{BENCH}.json"' in text
    rounds=int(re.search(r'^NUM_ITERATIONS=(\d+)',text,re.M)[1])
    fanout=list(map(int,re.search(r'^OUTPUT_COUNTS=\(([0-9 ]+)\)',text,re.M)[1].split()))
    tasks=sorted(set(Path(v).name for v in re.findall(r'sbatch\s+(?:--dependency=\S+\s+)?(\S+\.slurm)',text)))
    assert len(fanout)==rounds and len(tasks)==2
    return dict(rounds=rounds,requested_per_call=fanout,slurm_files=tasks,
                missing_in_zip=[v for v in tasks if not any(p.endswith('/'+v) for p in names)])

def one(source):
    v,=source
    return v

def params(raw,prompt):
    tree=ast.parse(raw)
    top=one(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='generate_output')
    defaults={key.arg:val for key,val in zip(top.args.args[::-1],top.args.defaults[::-1])}
    branch=one(n for n in ast.walk(top) if isinstance(n,ast.FunctionDef) and n.name=='generate_inference')
    def options(fn):
        n=one(n for n in ast.walk(branch) if isinstance(n,ast.Call) and ast.unparse(n.func)==fn)
        return {t.arg:ast.unparse(t.value) for t in n.keywords}
    gen=options('model.generate')
    chat=options('tokenizer.apply_chat_template')
    limits=[n.value for n in top.body if isinstance(n,ast.Assign)
            and ast.unparse(n.targets[0])=='max_seq_len']
    assert len(limits)==2 and ast.unparse(limits[0])=='tokenizer.model_max_length'
    limit=ast.literal_eval(limits[-1])
    text=ast.unparse(top)
    assert "'../benchmarks/defects4j_subset.txt'" in text
    assert "benchmark_name == 'defects4j' and proj not in subset_rtt" in text
    assert 'len(tokenizer(buggy_code).input_ids)' in text and 'oss_response_filter(generated)' in text
    init=one(ast.literal_eval(n.value) for n in ast.parse(prompt).body if isinstance(n,ast.Assign)
             and ast.unparse(n.targets[0])=='TEMPLATE_INITIAL_INSTRUCTION')
    assert all(k in init for k in ['<bug_start>','<bug_end>','complete method'])
    assert 'revision' not in {k.arg for n in ast.walk(tree) if isinstance(n,ast.Call) and
                              ast.unparse(n.func).endswith('.from_pretrained') for k in n.keywords}
    return dict(defaults={k:ast.literal_eval(defaults[k]) for k in
                ('num_outputs','max_new_tokens','seed','is_lora')},sequence_limit=limit,
                truncation=chat['truncation']=='True',input_limit=chat['max_length'],
                generation_limit=gen['max_new_tokens'],beams=int(gen['num_beams']),
                returns=gen['num_return_sequences'],do_sample_explicit='do_sample' in gen,
                model_revision_explicit=False,complete_method=True,marker_pair=True)

def main():
    cfg=args();data,names,dev=inputs(cfg)
    bench=identifiers(data[BENCH])
    seq=data[SUB].decode('ascii').splitlines()
    assert all(re.fullmatch(r'[A-Za-z]+-[1-9][0-9]*',v) for v in seq) and len(seq)==len(set(seq))
    subset=set(seq);both=bench&subset
    projects=sorted({k.split('-')[0] for k in dev})
    def counts(s):
        collect=Counter(k.split('-')[0] for k in s)
        return {k:collect[k] for k in projects}
    blob=(ROOT/'prompt-seal.json').read_bytes()
    assert sha(blob)==PROMPTS
    local=json.loads(blob)
    fixed={k:local[k] for k in ('allocated','eligible','generated','limit','reserve','model')}
    fixed['transformers']=local['packages']['transformers']
    req=dict(re.findall(r'^([\w-]+)==(\S+)',data['requirements.txt'].decode(),re.M))
    stats=dict(paper_reported=217,benchmark_ids=len(bench),subset_ids=len(subset),
               subset_not_in_benchmark=len(subset-bench),filtered_ids=len(both),
               filtered_projects=len({k.split('-')[0] for k in both}),dev=len(dev),
               dev_in_benchmark=len(dev&bench),dev_in_filter=len(dev&both),
               dev_by_project=counts(dev),dev_in_benchmark_by_project=counts(dev&bench),
               dev_in_filter_by_project=counts(dev&both))
    out=dict(record='https://zenodo.org/records/15294696',archive_sha256=SHA,archive_md5=MD5,
             dev_sha256=DEV,prompt_seal_sha256=PROMPTS,program_sha256=sha(Path(__file__).read_bytes()),
             member_pins={k:sha(v) for k,v in data.items()},ids=stats,local=fixed,
             dependency_pins={k:req[k] for k in ('torch','peft','transformers','accelerate')},
             launchers={k:schedule(data[k],names) for k in SH},
             static_params=params(data[GEN],data[TEMPLATE]),executed_author_scripts=0,
             new_generations=0,new_labels=0,new_independent_defects=0)
    print(json.dumps(out,sort_keys=True,indent=2))

if __name__=='__main__':
    if not __debug__:raise SystemExit('run with checks enabled')
    main()
