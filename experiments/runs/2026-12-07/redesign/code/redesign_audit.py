"""Audit frozen memberships, fold boundaries and scheduler invariants."""
import csv,json,hashlib
from pathlib import Path
from dataclasses import replace
from collections import Counter
from redesign_replay import execute
from redo_schedule_design import Candidate

def run(root):
    rows=[json.loads(s) for s in (root/'pool-v2/manifest.jsonl').read_text().splitlines()]
    original=[json.loads(s) for s in (root/'pool/manifest.jsonl').read_text().splitlines()]
    labels={r['id']:r for r in rows};ids=set(labels)
    assert len(rows)==len(ids)==9321
    changes=[]
    for a,b in zip(original,rows,strict=True):
        assert a['id']==b['id']
        if a!=b:
            assert a['split']!='test' and b['split']!='test'
            label_fields={'correct','label_basis','review'}
            assert {k:v for k,v in a.items() if k not in label_fields}=={k:v for k,v in b.items() if k not in label_fields}
            assert b['label_basis']=='exhaustive_java_guard_review' and b['review']['correct']==b['correct']
            changes.append(b['id'])
    assert len(changes)==5
    settings=json.loads((root/'scores/settings.json').read_text());folds=[]
    for fold in settings['folds']:
        groups=[];counts={}
        for name,part in fold.items():
            assert all(labels[i]['split']!='test' and labels[i]['correct'] in (0,1) for i in part)
            group={(labels[i]['project'],labels[i]['bug']) for i in part};groups.append(group)
            counts[name]=dict(candidates=len(part),defects=len(group),positive=sum(labels[i]['correct'] for i in part))
        assert len(set.union(*groups))==sum(map(len,groups))
        folds.append(counts)
    for density in (1,3,5,10):
        scored=list(csv.DictReader((root/'scores'/f'prefix-{density}.csv').open()))
        assert len(scored)==9321 and {r['id'] for r in scored}==ids
        assert all(0<=float(r['p'])<=1 and 0<=float(r['u'])<1 and float(r['feature_seconds'])>=0 for r in scored)
        online=list(csv.DictReader((root/'replay'/f'online-input-{density}.csv').open()))
        assert not {'correct','passed','status','seconds','true_cost'}.intersection(online[0])
    a=Candidate('a','P','1','test','passed',2.,True,1,1,3.,.2,.1,1.,3.)
    b=replace(a,identifier='b',correct=0,generation=2.,probability=.8)
    assert execute([a,b],'generation',0,5,False)['returned_id']=='a'
    assert execute([a,b],'generation',0,5,False,'best')['returned_id']=='b'
    assert execute([a,b],'generation',0,5,True,'best')['attempted']==0
    unknown=execute([replace(a,correct=None)],'generation',0,5,False)
    assert unknown['correct_lower']==0 and unknown['correct_upper']==1
    timeout=execute([replace(a,seconds=6.)],'generation',0,5,False)
    assert timeout['attempted']==1 and timeout['returned_id']==''
    data=list(csv.DictReader((root/'replay/by_defect.csv').open()))
    index={(r['density'],r['features'],r['budget'],r['rule'],r['project'],r['bug'],r['arm']):r for r in data}
    count=0
    for key,row in index.items():
        if key[-1]!='joint' or float(row['beta'])!=0:continue
        baseline=index[(*key[:-1],'ratio')]
        assert {k:v for k,v in row.items() if k!='arm'}=={k:v for k,v in baseline.items() if k!='arm'}
        count+=1
    coverage={split:dict(Counter('unknown' if r['correct'] is None else str(r['correct']) for r in rows if r['split']==split))
              for split in ('train','cal','test')}
    result=dict(candidate_count=len(rows),development_label_updates=changes,folds=folds,coverage=coverage,
        zero_beta_identical_replay_pairs=count,scheduler_checks=['First versus best return','Best-return scoring costs',
        'Unknown-label correctness bounds','Late candidate rejection','No labels/outcomes in online decision records'],
        checkpoint_count=len(list((root/'scores').glob('head-*.pt'))),
        limitations=['Historical validation durations exclude cleanup; replay is not a new end-to-end timing measurement',
                    'Live validation includes cleanup and rejects late passing results',
                    'Only 18 development defects and 23 test defects have known correct candidates'])
    assert result['checkpoint_count']==60
    (root/'audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]))
