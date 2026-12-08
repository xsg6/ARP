"""Before live arms, verify fresh embeddings and frozen head inference against archived outputs."""
import argparse,csv,json,socket,time
from pathlib import Path
import numpy as np

def run(root,previous,optimization):
    protocol=json.loads((root/'protocol.json').read_text());bug=protocol['defects'][0];gpu=protocol['physical_gpus_selected_at_launch'][0]
    limits=dict(min_cosine=.999,max_relative_feature_error=.035,max_absolute_probability_error=.01)
    records=[]
    cache=np.load(previous/'features-batched.npz',allow_pickle=False);lookup={s:i for i,s in enumerate(cache['ids'])}
    old_x=cache['diff'];old_h=cache['prefix']
    for mode in ('hard-last','hard-fusion5'):
        key='parity-'+mode;client=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);client.settimeout(240)
        client.connect(str(root/f'gpu-{gpu}.sock'))
        client.sendall((json.dumps(dict(key=key,defect=bug,mode=mode,deadline=time.monotonic()+240))+'\n').encode())
        with client.makefile('rb') as f:response=json.loads(f.readline())
        client.close();assert response['ok'],response
        data=np.load(response['artifact'],allow_pickle=False);indices=[lookup[s] for s in data['ids']];metrics=[]
        for name,a,b in [('edit',old_x[indices],data['diff']),('prefix',old_h[indices],data['prefix'])]:
            aa=a.astype(float).reshape(len(indices),-1);bb=b.astype(float).reshape(len(indices),-1)
            cos=(aa*bb).sum(1)/(np.linalg.norm(aa,axis=1)*np.linalg.norm(bb,axis=1))
            rel=np.linalg.norm(aa-bb,axis=1)/np.linalg.norm(aa,axis=1)
            metrics.append(dict(block=name,min_cosine=float(cos.min()),max_relative_error=float(rel.max())))
        old={r['id']:r for r in csv.DictReader((optimization/'hard-negative-scores'/mode/'predictions.csv').open())}
        error=max(abs(p-float(old[i]['p'])) for i,p in zip(response['ids'],response['p']))
        passing=all(r['min_cosine']>=limits['min_cosine'] and r['max_relative_error']<=limits['max_relative_feature_error'] for r in metrics) and error<=limits['max_absolute_probability_error']
        records.append(dict(model=mode,defect=bug,candidates=len(indices),blocks=metrics,max_absolute_probability_error=error,passed=passing))
    result=dict(scope='Pre-main numerical parity on fixed first hash-selected defect, no fitting or parameter selection',
        limits=limits,records=records,passed=all(r['passed'] for r in records))
    (root/'parity.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
    assert result['passed'],'Investigate numerical mismatch before main run'

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('root','previous','optimization'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.root,a.previous,a.optimization)
