"""Check archive identity, membership and active settings by a second parsing method."""
from pathlib import Path
import hashlib,io,json,re,tokenize,zipfile,collections
from art_manifest import ROOT,BASE,GEN,TEMPLATE,SUB,BENCH,SH,ALLOW,args,sha

def main():
    cfg=args()
    report=ROOT/'art-manifest.json'
    x=json.loads(report.read_bytes())
    assert x['program_sha256']==sha((ROOT/'art_manifest.py').read_bytes())
    with cfg.archive.open('rb') as f:
        assert hashlib.file_digest(f,'md5').hexdigest()==x['archive_md5']=='8c4129ac02624816f931ad57dd4f8be4'
    with zipfile.ZipFile(cfg.archive) as z:
        assert set(x['member_pins'])==set(ALLOW)
        parts={n:z.read(BASE+n) for n in ALLOW}
        assert {n:sha(raw) for n,raw in parts.items()}==x['member_pins']
        filenames={name.split('/')[-1].lower() for name in z.namelist()}
    # This file places one project identifier at the start of each entry line.
    keys=[v.decode() for v in re.findall(rb'(?m)^[ \t]*"([A-Za-z]+-\d+)"\s*:\s*\{',parts[BENCH])]
    ids=parts[SUB].decode().split()
    assert len(set(keys))==len(keys)==525 and len(set(ids))==len(ids)==215
    assert all(keys.count(k)==1 for k in ids)
    assert len({key.split('-')[0] for key in ids})==17
    assert sha(cfg.dev.read_bytes())==x['dev_sha256']
    dev=sorted(json.loads(cfg.dev.read_bytes())['metadata'])
    stats=x['ids']
    assert [len(dev),len(keys),len(ids)]==[stats['dev'],stats['benchmark_ids'],stats['subset_ids']]
    assert stats['filtered_ids']==len(ids) and stats['subset_not_in_benchmark']==0
    for label,scope in [('dev',dev),('dev_in_benchmark',keys),('dev_in_filter',ids)]:
        known=[v for v in dev if v in scope]
        assert len(known)==stats[label]
        assert collections.Counter(k.split('-')[0] for k in known)==stats[label+'_by_project']
    required=set()
    for name in SH:
        script=parts[name].decode().splitlines()
        counts,=[l for l in script if l.strip().startswith('OUTPUT_COUNTS=')]
        c=list(map(int,re.findall(r'\d+',counts)))
        launch=x['launchers'][name]
        assert c==launch['requested_per_call']==[10,5,3,2,2]
        assert launch['rounds']==len(c)==5
        lines=[l.split('#')[0] for l in script]
        refs={v.split('/')[-1] for line in lines for v in line.split() if v.endswith('.slurm')}
        assert refs==set(launch['slurm_files'])==set(launch['missing_in_zip'])
        required.update(refs)
    assert len(required)==3 and not (required & filenames)
    # Python token stream ignores all commented alternatives, including unused beam counts.
    clean=''.join(t.string for t in tokenize.tokenize(io.BytesIO(parts[GEN]).readline)
        if t.type not in (tokenize.COMMENT,tokenize.NL,tokenize.NEWLINE,tokenize.ENCODING,
                          tokenize.INDENT,tokenize.DEDENT))
    src=clean.split('model.generate(')
    assert len(src)==2
    params=src[1].split(')',1)[0]
    fields=dict(v.split('=',1) for v in params.split(',') if v)
    check=x['static_params']
    assert int(fields['num_beams'])==check['beams']==10
    assert fields['num_return_sequences']==check['returns']=='num_outputs'
    assert 'do_sample' not in fields and not check['do_sample_explicit']
    assert fields['max_new_tokens']==check['generation_limit'].replace(' ','')
    assert 'truncation=True' in src[0] and check['truncation']
    assert 'max_length='+check['input_limit'].replace(' ','') in src[0]
    assert src[0].rpartition('max_seq_len=')[2].startswith('16383')
    assert check['sequence_limit']==16383
    for label,value in check['defaults'].items():
        assert label+('=' if label in ('seed','is_lora') else ':int=')+str(value) in src[0]
    assert b'<bug_start>' in parts[TEMPLATE] and b'<bug_end>' in parts[TEMPLATE]
    assert 'projnotinsubset_rtt' in clean and 'defects4j_subset.txt' in clean
    for k,v in x['dependency_pins'].items():
        assert k+'=='+v in parts['requirements.txt'].decode().splitlines()
    assert x['new_generations']==x['new_labels']==x['new_independent_defects']==0
    z=dict(checked_archive_bytes=cfg.archive.stat().st_size,archive_md5_match=True,
           pinned_members=len(parts),program_sha256=sha(Path(__file__).read_bytes()),
           report_sha256=sha(report.read_bytes()),paper_minus_packaged_count=stats['paper_reported']-len(ids),
           benchmark_not_in_subset=len(keys)-len(ids),dev_outside_filter=sum(k not in ids for k in dev),
           unique_missing_wrappers=len(required),checked_ids=True,checked_settings=True)
    print(json.dumps(z,sort_keys=True,indent=2))

if __name__=='__main__':
    if not __debug__:raise SystemExit('run with checks enabled')
    main()
