from pathlib import Path
import datetime, hashlib, json, os, subprocess, time
ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
PRIOR = BASE / 'chapter3-supplement-20261208'
MODELS = Path('/home/keyan/TYY/models')
PY = '/home/keyan/TYY/.venv/bin/python'

def scalar(x):
    if type(x).__module__.startswith('numpy'):
        return x.tolist() if hasattr(x, 'tolist') else x.item()
    raise TypeError(type(x).__name__)

def read(path):
    return json.loads(Path(path).read_text())

def save(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.partial')
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False, default=scalar) + '\n')
    temp.replace(path)

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def rows():
    return [json.loads(s) for s in (ROOT/'manifest.jsonl').read_text().splitlines()]

def inventory():
    raw = subprocess.check_output(['nvidia-smi','--query-gpu=index,uuid,memory.free','--format=csv,noheader,nounits'], text=True)
    return [dict(index=int(a.strip()),uuid=b.strip(),free=int(c.strip())) for a,b,c in (s.split(',') for s in raw.splitlines())]

def choose_gpu(minimum=3000):
    if os.environ.get('RR_FORCE_CPU')=='1':
        os.environ['CUDA_VISIBLE_DEVICES']=''
        return dict(device='cpu',reason='Bounded recovery after GPU resource failures')
    available = inventory(); chosen = max(available, key=lambda x:x['free'])
    if chosen['free'] < minimum:
        os.environ['CUDA_VISIBLE_DEVICES']=''
        return dict(device='cpu', inventory=available, reason='No currently available GPU meets reserved-memory minimum')
    os.environ['CUDA_VISIBLE_DEVICES'] = chosen['uuid']
    return dict(device='cuda', selected=chosen, inventory=available)

def verify():
    for p, expected in read(ROOT/'frozen.json')['files'].items():
        assert sha(ROOT/p) == expected, p

def positions(k):
    assert k in (1,2,5,10)
    return [10*j//k-1 for j in range(1,k+1)]

def atomic_npz(path, **arrays):
    import numpy as np
    temp = Path(path).with_suffix('.partial')
    with temp.open('wb') as f:
        np.savez_compressed(f, **arrays)
    temp.replace(path)
