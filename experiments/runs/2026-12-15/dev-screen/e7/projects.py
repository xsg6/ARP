"""Project detail and original pair intersections. No new policy."""
import sys,hashlib,json
from pathlib import Path
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def get(p,h):
    assert hashlib.sha256(p.read_bytes()).hexdigest()==h
    return read(p)
f=read(D/'lock.json')['inputs']
v=get(D/'plans.json',read(D/'sealed.json')['plans'])
summary=get(D/'summary.json',read(D/'run.json')['artifacts']['summary.json'])
info=read(D/'overlap.json')
out={};hits=set()
for g in ('qwen','deepseek'):
    p=get(D.parent/'e5'/(g+'_plans.json'),f['e5/'+g+'_plans.json'])
    ev=get(D.parent/'e1'/(g+'_events.json'),f['e1/'+g+'_events.json'])
    stats=defaultdict(lambda:defaultdict(Counter))
    for b,z in v.items():
        project=b.split('-')[0];t=p[b]
        for m,a in z['data'][g]['arms'].items():
            s=stats[project][m];s['defects']+=1
            s['pool']+=len(t['order']);s['static']+=len(t['order'])-len(t['keep'])
            s['eligible']+=len(t['keep']);s['selected']+=len(a['check']);s['submitted']+=len(a['submitted'])
            s['static_compilable']+=sum(ev[b][i][1]!='compile_failed' for i in t['order'] if i not in t['keep'])
            s['valid']+=sum(x in ('reject','retain') for x in a['states'].values())
            s['new']+=len(t['keep'])-len(a['order'])
            s['new_compilable']+=sum(ev[b][i][1]!='compile_failed' for i in t['keep'] if i not in a['order'])
            s['cheap_s']+=t['arms']['cheap']['prep']
            s['group_s']+=0 if m=='all' else t['arms']['win' if m=='window' else 'lex']['ns']/1e9
            s['restore_s']+=(z['checkout_ns']+z['cleanup_ns'])/1e9 if a['check'] else 0
            s['compute_s']+=a['ns']/1e9;s['jvm_s']+=a['jvm_ns']/1e9
    for row in stats.values():
        for m,s in row.items():
            s['preparation_s']=sum(s[k] for k in ('cheap_s','group_s','restore_s','compute_s'))
    for m,k in summary[g]['info'].items():
        for x in ('static','selected','submitted','valid','new'):assert sum(t[m][x] for t in stats.values())==k[x]
    w,l=[set(map(tuple,info[g][k]['existing_pairs'])) for k in ('win','lex')]
    gaps=info[g]['known_delay'];hits.update(gaps)
    out[g]=dict(projects=stats,unique_window=[[b,i,j,v[b]['data'][g]['arms']['all']['condition']] for b,i,j in sorted(w-l)],
                unique_text=[list(t) for t in sorted(l-w)],delay_on_hits=sum(gaps.values())/len(gaps))
    print(g,len(w-l),len(l-w),'project sums OK')
out['distinct_defects_with_hits']=len(hits)
if sys.argv[1:]==['save']:
    with (D/'projects.json').open('x',encoding='utf8',newline='\n') as h:
        h.write(json.dumps(out,separators=(',',':'),allow_nan=False)+'\n')
else:assert read(D/'projects.json')==out
print('Project detail OK')
