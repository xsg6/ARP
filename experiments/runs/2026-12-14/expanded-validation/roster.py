from shared import *
def create():
    old={x['id'] for x in lines(POOL/'roster.jsonl')}
    used={r['defect'] for r in lines(D/'historical.jsonl')+lines(D/'semantic.jsonl')}
    dev={r['id'] for r in read(D/'new-cohort.json')}
    projects={b.split('-')[0] for b in old|used|dev}
    assert not old&dev and used<=old and len(old)==395 and len(dev)==78
    allrows=[];active=set()
    for f in sorted((HOME/'tools/defects4j/framework/projects').glob('*/active-bugs.csv')):
        proj=f.parent.name
        with f.open() as stream:
            for row in list(csv.reader(stream))[1:]:
                bug=proj+'-'+str(int(row[0]))
                assert bug not in active;active.add(bug)
                if bug in old:continue
                group='development' if bug in dev else 'seen_project' if proj in projects else 'independent'
                allrows.append(dict(id=bug,project=proj,bug=str(int(row[0])),buggy_revision=row[1],fixed_revision=row[2],metadata=str(f.parent),executable='defects4j',harness='2.0.1/java8',phase=group))
    allrows.sort(key=lambda x:hashorder(x['id']))
    groups0=collections.Counter(x['phase'] for x in allrows)
    fresh={r['id'] for r in allrows if r['phase']=='independent'}
    assert fresh.isdisjoint(used|dev|old) and {b.split('-')[0] for b in fresh}.isdisjoint(projects)
    assert len(fresh)==323 and dev<=active
    jsonl(X/'subjects.jsonl',allrows)
    save(X/'roster-audit.json',dict(utc=now(),active=len(active),prior_active=len(old&active),prior_inactive=sorted(old-active),by_phase=groups0,
        by_project=collections.Counter(x['project'] for x in allrows),independent_projects=sorted({b.split('-')[0] for b in fresh}),fit_defect_overlap=0,prior_project_overlap=0,sha256=sha(X/'subjects.jsonl')))
    print(read(X/'roster-audit.json'))
def control_one(row):
    root=reference_root(row)
    if row['phase']=='development':return next(x for x in read(NEW/'controls-final.json') if x['id']==row['id'])
    dirs(root,'work','controls','references','roster','roster-logs')
    item=fs.build_one(row,root,300)
    entry=dict(id=row['id'],status=item['status'],eligible=False)
    if item['status']=='ready':
        for v in ['b','f']:
            path=root/'controls'/(item['id']+'-'+v+'.json')
            rec=read(path) if path.exists() else fs.validation_job(item,root,300,v,1)
            if rec['status'] in fs.TRANSIENT and rec['attempt']==1:rec=fs.validation_job(item,root,300,v,2)
            entry[v]=rec['status']
        entry['eligible']=entry['b']=='tests_failed' and entry['f']=='passed'
    return entry
def run():
    from concurrent.futures import ThreadPoolExecutor,as_completed
    guard=lock('controls')
    assert sha(X/'subjects.jsonl')==read(X/'roster-audit.json')['sha256']
    rows=subjects();dirs(X,'admission')
    def one(r):
        p=X/'admission'/(r['id']+'.json')
        if not p.exists():
            try:info=control_one(r)
            except Exception as e:
                log('control_failure',defect=r['id'],traceback=traceback.format_exc()[-800:])
                try:info=control_one(r)
                except Exception as e:info=dict(id=r['id'],status='infrastructure_failure',eligible=False,error=repr(e))
            save(p,dict(**info,phase=r['phase'],utc=now()))
        return read(p)
    results=[]
    order={'development':0,'independent':1,'seen_project':2}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for future in as_completed([pool.submit(one,r) for r in sorted(rows,key=lambda x:order[x['phase']])]):
            results.append(future.result())
            save(X/'controls-status.json',dict(utc=now(),total=len(rows),completed=len(results),eligible=sum(x['eligible'] for x in results),outcomes=collections.Counter((x['status']+':'+x.get('b','-')+':'+x.get('f','-')) for x in results)))
    log('controls_done',n=len(results))
if __name__=='__main__':
    if sys.argv[1]=='prepare':create()
    else:run()
