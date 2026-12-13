from expdata import *
import csv,io

def output(tag):
    path=HERE/tag;out=HERE/'publication'/tag;out.mkdir(exist_ok=True,parents=True)
    data=read(path/'results.json')
    rows=lines(path/'by-defect.jsonl')
    assert data['tag']==tag
    results=data['full']
    arms=results['arms']
    if tag=='historical':
        assert (results['candidates'],results['known_positive'],results['repairable'],results['target_defects'])==(4493,58,23,197)
        assert arms['apostle_strict']['support']==0 and arms['apostle_strict']['valid']==False
        assert arms['apostle_top5']['support']==read(path/'retrieval-audit.json')['target']['relaxed']
        save(out/'retrieval-audit.json',read(path/'retrieval-audit.json'))
        if (HERE/'matched/report.json').exists():save(out/'semantic.json',read(HERE/'matched/report.json'))
    if (path/'entropy-audit.json').exists():save(out/'entropy-audit.json',read(path/'entropy-audit.json'))
    for name,v in arms.items():
        if not v['valid']:continue
        rr=[r for r in rows if r['method']==name and r['scope']=='full']
        assert len(rr)==len(set(r['defect'] for r in rr))==results['target_defects']
        assert sum(r['n'] for r in rr)==results['candidates']
        assert sum(len(r['ranks']) for r in rr)==results['known_positive']
        if results['repairable']:assert math.isclose(sum(r['rr'] for r in rr)/results['repairable'],v['mrr'])
        assert all(r['hit180']<=r['hit600']<=r['hit1800'] for r in rr)
        assert all(v['hits'][str(k)]==sum(int(bool(r['ranks']) and min(r['ranks'])<=k) for r in rr) for k in (1,5,10,20))
    def table(name,cols,records):
        data=io.StringIO();writer=csv.writer(data,lineterminator='\n')
        writer.writerow(cols);writer.writerows(records)
        (out/name).write_text(data.getvalue(),encoding='utf-8')
    table('ranking.csv',['method','support','all_scores_tied_defects','Top1','Top5','Top10','Top20','MRR','replay180','replay600','replay1800','dev95_K','dev95_test_kept','dev95_test_selected'],
        [[m,v['support'],v['all_tied'],*[v['hits'][str(k)] for k in (1,5,10,20)],v['mrr'],*[v['replay'][str(k)]['hit'] for k in (180,600,1800)],*[v.get('goal95',{}).get(k) for k in ['k','kept','selected']]] for m,v in arms.items() if v['valid']])
    table('paired.csv',['comparison','n','delta_mrr','wins','losses','lower95','upper95'],
        [[name,k['mrr']['n'],k['mrr']['mean'],k['mrr']['wins'],k['mrr']['losses'],*k['mrr']['ci95']] for name,k in results['paired'].items() if k['mrr']])
    cols=['method','defect','n','support','distinct','ranks','hit180','hit600','hit1800','unknown600','attempts600']
    table('defects.csv',cols,[[r[k] if k!='ranks' else ' '.join(map(str,r[k])) for k in cols] for r in rows if r['scope']=='full'])
    save(out/'scope.json',{k:{a:b for a,b in v.items() if a!='paired'} for k,v in data.items() if k in ['full','ods_subset','shared']})
    files=[path/'rank-inputs.jsonl',path/'by-defect.jsonl',path/'results.json',*sorted(HERE.glob('*.py')),HERE/'protocol.json']
    if tag=='historical':
        files+=[SRC/'results'/('primary-'+v+'-fusion-10-attention-rank.npz') for v in ['full','passing']]
        files+=list(sorted((HERE/'matched').glob('*.pt')))
    save(out/'run.json',dict(tag=tag,report_utc=data['utc'],kind=data['kind'],verified=True,sha256={str(p.relative_to(HOME)):sha(p) for p in files}))
    record('export_verified',tag=tag,methods=len(arms),eligible=results['repairable'])
if __name__=='__main__':output(sys.argv[1])
