"""Closed defects and atomic pair counts only. No sequential significance tests."""
from aris_queue import X,Q,read,lines,GEN,data,save,now,subjects,BASE,D,collections,spec,sha,sys
from common import write
def snapshot():
    state=read(Q/'queue_state.json')
    prior=read(BASE/'full-target-timing-20261209/status.json')
    groups=subjects()
    payload=dict(utc=now(),queue_id=state['run_id'],queue_counts=state['counts'],controls=read(X/'controls-status.json'),
        prior_serial={k:prior.get(k) for k in ('completed','planned','phase')},budget_serial=read(D/'status.json')['phase'],
        eligible=collections.Counter(r['phase'] for r in groups if read(X/'admission'/(r['id']+'.json'))['eligible']),
        active={},pools={},completed=False)
    for key,job in state['jobs'].items():
        if job['status']=='running':
            p=X/'logs'/f'{key}.json'
            if p.exists():
                log=read(p)
                if log['utc']>=job['started']:
                    payload['active'][key]=dict(start=log['utc'],gpu=[r['index'] for r in log['resource'].get('chosen',[])],attempt=log['attempt'])
    totals=collections.Counter()
    for name in GEN:
        root=data(name);pool={}
        generated=[read(p) for p in (root/'generation').glob('*.json')]
        validated=[read(p) for p in (root/'validation').glob('*.json')]
        count=sum(2 for f in (root/'draws').glob('*/*.json'))
        for phase in ('development','independent','seen_project'):
            g=[r for r in generated if r['phase']==phase];v=[r for r in validated if r['phase']==phase]
            rows=[a for r in v for a in r['records']]
            info=dict(assigned=sum(s['phase']==phase for s in groups),closed=len(g),generated=sum(r['draws']==50 for r in g),
                      too_long=sum(r['status']=='prompt_too_long' for r in g),ineligible=sum(r['status']=='ineligible' for r in g),
                      closed_draws=sum(r['draws'] for r in g),parsed=sum(r.get('counts',{}).get('parsed',0) for r in g),
                      distinct_candidates=sum(r['unique'] for r in g),validation_closed=len(v),validated_candidates=len(rows),
                      passed=sum(a['status']=='passed' for a in rows),reference_matches=sum(a['correct']==1 for a in rows))
            totals.update(info)
            pool[phase]=dict(**info,statuses=collections.Counter(a['status'] for a in rows))
        payload['pools'][name]=dict(checkpointed_draws=count,cohorts=pool)
        totals['checkpointed_draws']+=count
    payload['totals']=totals
    payload['replay_ready']=all(j['status']=='completed' for k,j in state['jobs'].items() if not k.startswith('wall-'))
    payload['completed']=state['counts'].get('completed',0)==len(spec)
    if payload['replay_ready']:
        result={}
        for name in GEN:
            result[name]={}
            for kind in ('validated','supplement'):
                folder=X/'results'/'independent'/name/kind
                m=read(folder/'metrics.json')
                result[name][kind]={k:m[k] for k in ('defects','known_repairable','unknown_passing','metrics','comparisons')}
                result[name][kind]['overlap']=read(folder/'overlap.json')['count']
            if payload['completed']:
                result[name]['cold']=read(X/'timing'/'live'/name/'cold'/'paired.json')
        save(Q/'independent-summary.json',result)
        report=['# 独立项目配对分析','',payload['utc'],'','按生成模型分别报告。主分析只计测试通过且匹配参考修改的补丁。扩展标注单列。','',
                '| 生成器 | 标注 | 确认可修复缺陷 | 多位置减单位置 ΔMRR（95% CI） | 600 秒回放命中率差（95% CI） |',
                '|---|---|---:|---|---|']
        def fmt(c):
            if not c['n']:return '无有效配对'
            a,b=c['ci95']
            return f"{c['delta']:.4f} [{a:.4f}, {b:.4f}] (n={c['n']})"
        for name,entry in result.items():
            for k in ('validated','supplement'):
                m=entry[k];c=m['comparisons']
                report.append(f"| {name} | {k} | {m['known_repairable']} | {fmt(c['multi-vs-single']['rr'])} | {fmt(c['gate_cost-vs-light_cost']['resident600'])} |")
        report+=['','回放按原协议计入常驻评分估计和候选验证实测时间。配对自举按缺陷重采样 3000 次，区间跨零时方向尚不确定。完整对照与重叠分析见 results 目录。','']
        if payload['completed']:
            report+=['## 冷启动串行实测','','时间差为 gate_cost 减对照，单位为秒。','']
            for name,entry in result.items():
                for contrast,stats in entry['cold'].items():
                    report.append(f"- {name} {contrast}，命中率差 {fmt(stats['all_defects_hit'])}，耗时差 {fmt(stats['wall_seconds'])}，验证未完配对 {stats['incomplete']}。")
        else:report.append('串行冷启动实测尚未全部结束。')
        write(Q/'report.md','\n'.join(report)+'\n')
    save(Q/'progress.json',payload)
    return payload
if __name__=='__main__':
    x=snapshot()
    print(x['utc'],x['queue_counts'],x['active'],dict(x['totals']))
