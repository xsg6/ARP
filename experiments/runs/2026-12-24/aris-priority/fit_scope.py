"""Read only training identities and frozen protocols. Never read results or scores on held-out sets."""
from pathlib import Path
import csv,os,hashlib,json,subprocess,sys
from collections import Counter
D=Path(__file__).resolve().parent
A=D.parent/'reviewer-response-20261208'
B=D.parent/'budgeted-repair-20261213'
load=lambda f:json.loads(f.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def scope():
 assert sha(A/'splits.json')=='a324ec84a7bba7d42b992c88824ddf041b99e37c83307011f572e3ee0217d77e'
 fit=set(load(A/'splits.json')['primary']['fit_defects'])
 return fit
def main():
 from postcheck import enforce,guard,save
 from boundary_review import gate
 enforce();guard();gate();assert os.nice(0)>=19
 fit=scope()
 p=D.parent/'public-patches'
 rev=subprocess.check_output(['git','-C',str(p),'rev-parse','HEAD']).decode().strip()
 assert rev=='4eade97fd3a5dc206dc2f781bc92640ab90e8489'
 files={};indexed=Counter()
 for f in ['info.csv','info-ext.csv']:
  path=p/'Data Set'/f;files[f]=sha(path)
  with path.open(encoding='utf8') as stream:
   for row in csv.reader(stream):
    indexed['rows']+=1
    if row[1]+'-'+str(int(row[2])) in fit:indexed['inside_fit']+=1
 assert indexed['rows']==1871
 frozen={}
 for key,base,items in [('ranking',A,['splits.json','train.py','prepare.py']),('budget',B,['train.py','prepare.py','audit.json','semantic.jsonl'])]:
  manifest=load(base/'frozen.json')['files']
  for name in items:assert sha(base/name)==manifest[name]
  frozen[key]={k:manifest[k] for k in items}
  ref,=[v for k,v in manifest.items() if Path(k).name=='manifest.jsonl']
  frozen[key]['manifest_pin']=ref
 assert frozen['ranking']['manifest_pin']==frozen['budget']['manifest_pin']
 corpus=B/'2274_ori.jsonl';audit=load(B/'audit.json')
 assert sha(corpus)==audit['source_sha256']=='8f61e430b660abb097d4d66b60f80735f07c62fe22715afeb45feedd2c1d5f03'
 refs={}
 with corpus.open() as fp:
  for i,line in enumerate(fp):
   x=json.loads(line)['patch_info'];d=x['project']+'-'+str(int(x['bug_id']))
   if d in fit:refs['public-'+str(i)]=(d,x['patch_tool'])
 assert i+1==2274 and len(refs)==audit['public_by_partition']['fit']
 # Only provenance fields are retained. No model predictions, rankings or wall-clock outcomes.
 kept=set();origin=Counter();bugs=set();old=set()
 with (B/'semantic.jsonl').open() as fp:
  for line in fp:
   z=json.loads(line)
   if z['part']!='fit':continue
   assert z['defect'] in fit
   if z['source']=='existing':
    old.add(z['id']);origin['existing']+=1
   else:
    assert refs[z['id']]==(z['defect'],z['source']) and z['id'] not in kept
    kept.add(z['id']);bugs.add(z['defect'])
    origin['public_developer' if z['source'].lower() in ('developer','dev') else 'public_tool']+=1
 records=audit['semantic_dedup']['fit']
 assert len(kept)+len(old)==records['all']['rows']==sum(origin.values())
 assert origin['existing']==records['existing']['rows']
 assert origin['public_tool']+origin['existing']==records['no_developer']['rows']
 seeds=load(B/'protocol.json')['seed_list'];assert seeds==[11,23,37,53,71]
 paths=[B/'heads'/('%s-%s-%s.pt'%(a,b,c)) for a in ('all','no_developer','existing') for b in ('single','mean','multi') for c in seeds]
 assert all(f.is_file() and f.stat().st_size>0 for f in paths)
 gate()
 # Training summaries only. Primary variants all have the same fitting split.
 training=load(A/'training-domain-audit.json')['primary']
 sizes=Counter();num=0
 for v in load(A/'variants.json'):
  if v['split']!='primary':continue
  for seed in seeds:
   m=load(A/'heads'/v['name']/(str(seed)+'.json'))
   assert m['variant']==v and m['seed']==seed
   sizes[v['domain']+'-'+str(m['fit'])]+=1;num+=1
 assert num==160
 result=dict(program=sha(D/'fit_scope.py'),pins=frozen,fit_defects=len(fit),shibboleth_head=rev,
   tables=files,shibboleth_index=indexed,compass=sha(corpus),compass_rows=2274,compass_fit=len(refs),compass_fit_unique_defects=len({b for b,t in refs.values()}),
   retained_compass=len(kept),retained_compass_defects=len(bugs),fit_origins=origin,rows=sum(origin.values()),
   budget_head_files=len(paths),ranking_primary_head_sizes=sizes,ranking_eligible={k:v['candidates'] for k,v in training.items()},
   new_independent_units=0)
 save(D/'fit-scope.json',result)
 print('stored',sha(D/'fit-scope.json'),origin,sizes)
if __name__=='__main__':main()
