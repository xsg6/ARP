"""Run locally with the exact ARIS build_manifest.py identified by 'upstream'."""
import json,hashlib
from pathlib import Path
from aris_manifest_source import build
H=Path(__file__).resolve().parent
root='/home/keyan/TYY/thesis-experiments/expanded-validation-20261214'
upstream='676f77f0b4bb0d6e76a9188517f550d60fe4b1e6'
names=['Qwen2.5-Coder-7B-Instruct','deepseek-coder-6.7b-instruct']
blocks=json.loads((H/'blocks.json').read_text())
phases=[]
def stage(key,cmd,depends=()):
    phases.append(dict(name=key,depends_on=list(depends),template=dict(id=key,cmd='python '+cmd,expected_output='logs/'+key+'.done.json')))
last=None
results=[]
for i,bugs in enumerate(blocks):
    for k in ([1,0] if i%2==0 else [0,1]):
        n=names[k];s=f'{k}-{i}'
        g='generate-'+s;v='validate-'+s;p='predict-'+s;a='evidence-'+s
        stage(g,f'aris_generate.py {n} {i}',[last] if last else [])
        stage(v,f'validate_pool.py {n} {i} primary',[g])
        stage(p,f'score_empty.py {n} {i}',[g])
        stage(a,f'validate_pool.py {n} {i} supplement',[v])
        last=p;results.extend([a,p])
reports=[]
for k,n in enumerate(names):
    for phase in ['development','independent','seen_project']:
        for kind in ['validated','supplement']:
            key=f'report-{k}-{phase}-{kind}'
            stage(key,f'analysis14.py {n} {phase} {kind}',results)
            reports.append(key)
    # Both generators finish offline scoring before any inference about project transfer.
for k,n in enumerate(names):
    stage(f'wall-{k}',f'wall.py {n}',reports+(['wall-0'] if k else []))
manifest=build(dict(project='APR-expanded-20261214',cwd=root,conda='existing-venv',gpus=list(range(6)),max_parallel=2,oom_retry=dict(delay=12,max_attempts=3),phases=phases))
manifest.update(run_id='20261214T103102Z',upstream=upstream,builder_sha256=hashlib.sha256((H/'aris_manifest_source.py').read_bytes()).hexdigest(),frozen_commit='556d77b92b59ac9350985a85d504286a9b6d4114',runtime='ssh-nohup-venv',gpu_jobs_at_once=1)
keys={p['name'] for p in phases};assert len(keys)==len(phases)==630 and all(set(p['depends_on'])<=keys for p in phases)
(H/'aris-manifest.json').write_text(json.dumps(manifest,separators=(',',':'))+'\n',encoding='utf8')
print(len(phases),len(blocks),manifest['builder_sha256'])
