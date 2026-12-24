"""Offline cross-check. Parse the pinned CLI as data only. No imports from the ZIP."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
ZIP_SHA = '7ef6249fccf7b87b424ad437918eb1fdfe5d6f1f9d7752f7dad041cea23cd714'
# Initial, separate reading of the three file listings and the Linux amd64 tag.
ZEN = [('10578602',36810360121,'6d6eae507a68800a4aa1f0648860720c'),
       ('10578617',49103792892,'3f9087fba22197e2c1fa5a4e0f0e774a'),
       ('10592626',665449232,'f296b0b2f3e9d606587b0c1c74069cc3')]
IMAGE_SHA = 'sha256:8bc448a62ea81d73ab1bf65b606d042fb1127957b7fb0c6fd89ce599b2efb420'
IMAGE_SIZE = 18051218171
GIB = 2 ** 30

def require(ok, subject):
    if not ok:
        raise ValueError(subject)

def procedures(src):
    return {n.name:n for n in ast.walk(ast.parse(src)) if isinstance(n,ast.FunctionDef)}

def calls(proc):
    return sorted((n for n in ast.walk(proc) if isinstance(n,ast.Call)),
                  key=lambda n:(n.lineno,n.col_offset))

def chain(proc, names):
    seen = [n.func.attr for n in calls(proc)
            if isinstance(n.func,ast.Attribute) and n.func.attr in names]
    require(seen == names, proc.name)
    return seen

def check(project, catalog):
    require(sha256(project.read_bytes()).hexdigest() == ZIP_SHA,'archive pin')
    with zipfile.ZipFile(project) as z:
        base = z.namelist()[0]
        sources = {f:z.read(base+f) for f in ['gitbug-java','gitbug/bug.py','bin/act']}
    pins = {k:sha256(v).hexdigest() for k,v in sources.items()}
    frozen = json.loads((ROOT/'gitbug-lock.json').read_bytes())['pins']
    require(all(pins[name] == frozen[name] for name in ['gitbug-java','bin/act']), 'tool pins')
    cli = procedures(sources['gitbug-java'])
    bug = procedures(sources['gitbug/bug.py'])
    steps = chain(cli['setup'],['__setup_base_image','__setup_exports',
                                '__setup_exports','__setup_act_cache'])
    data = json.loads(catalog.read_bytes())
    require(data['artifact_bodies_fetched']==0, 'scope')
    files = data['zenodo']
    urls = [n.value for n in ast.walk(cli['setup']) if isinstance(n,ast.Constant)
            and isinstance(n.value,str) and n.value.startswith('https://')]
    require(len(urls) == len(files) == len(ZEN), 'file count')
    for url, item, (rid,size,md5) in zip(urls,files,ZEN):
        require(item['record'] == rid and item['bytes'] == size and
                item['catalog_checksum'] == 'md5:'+md5, 'catalog drift '+rid)
        require(url == f"https://zenodo.org/records/{rid}/files/{item['name']}?download=1"
                and item['api'] == f'https://zenodo.org/api/records/{rid}/files',rid)
    im = data['registry']
    strings = {n.value for n in ast.walk(cli['__setup_base_image'])
               if isinstance(n,ast.Constant) and isinstance(n.value,str)}
    require(im['repo']+':'+im['tag'] in strings and 'gitbug-java:base' in strings,
            'source tag')
    require(im['api'] == f"https://hub.docker.com/v2/repositories/{im['repo']}/tags/{im['tag']}",
            'registry')
    plat = im['platform']
    require(plat['architecture']=='amd64' and plat['os']=='linux' and
            im['tag_digest']==plat['digest']==IMAGE_SHA and
            im['tag_full_size']==plat['size']==IMAGE_SIZE,'registry drift')
    extraction = chain(cli['__setup_exports'], ['extractall','copytree','rmtree','remove'])
    cache = chain(cli['__setup_act_cache'], ['extractall','remove'])
    workflow = bug['__create_replication_workflow']
    require(any(isinstance(n,ast.Subscript) and isinstance(n.value,ast.Call) and
                ast.unparse(n.value.func)=='os.listdir' and ast.literal_eval(n.slice)==0
                for n in ast.walk(workflow)), 'workflow selector')
    require(any(isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and
                ast.unparse(n.iter.func)=='os.listdir' and
                any(isinstance(x,ast.Return) for x in ast.walk(n))
                for n in ast.walk(bug['__get_diff_path'])), 'diff selector')
    run, = [n for n in calls(bug['run']) if ast.unparse(n.func)=='executor.run_tests']
    require(any(k.arg=='offline' and ast.literal_eval(k.value) is True
                for k in run.keywords),'offline option')
    zen_bytes = sum(f['bytes'] for f in files)
    total = zen_bytes + plat['size']
    require(total == sum(n for _,n,_ in ZEN)+IMAGE_SIZE == 104630820416, 'accounting')
    return dict(input_sha256=pins, zip_sha256=ZIP_SHA,
                catalog_sha256=sha256(catalog.read_bytes()).hexdigest(),
                setup_order=steps, export_calls=extraction, cache_calls=cache,
                catalog_files=len(files), zenodo_bytes=zen_bytes, linux_amd64_bytes=plat['size'],
                listed_bytes=total, listed_GiB=round(total/GIB,6),
                download_cap_GiB=160, nominal_balance_bytes=160*GIB-total,
                nominal_balance_GiB=round(160-total/GIB,6),
                disk_ceiling_GiB=320, reserve_per_volume_GiB=100,
                entry_rules_checked=['workflow','diff','offline_argument'],
                catalog_crosscheck='match', installed_peak_GiB=None,
                acquired_artifacts=0, reproduced_defects=0, new_independent_admissions=0)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=ROOT/'gitbug.local')
    parser.add_argument('--catalog',type=Path,default=ROOT/'gitbug-setup.json')
    args = parser.parse_args()
    print(json.dumps(check(args.project,args.catalog),indent=2,sort_keys=True))
