"""Read-only audit and scientific plots after both live cohorts have completed."""
import argparse,datetime,hashlib,json,subprocess
from collections import defaultdict
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def load(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')

def run(base):
    roots=[base/'live-e2e-20261207',base/'live-e2e-repairable-20261207']
    result=[];orphans=[];pids=set();reports=[]
    for root in roots:
        assert (root/'complete.json').exists()
        report=load(root/'analysis/report.json');assert report['complete'];reports.append(report)
        settings=load(root/'execution-settings.json');protocol=load(root/'protocol.json')
        assert sha(root/'protocol.json')==settings['protocol_sha256']
        for name,digest in settings['code'].items():assert sha(root/'code'/name)==digest,name
        for path,digest in settings['dependencies'].items():assert sha(Path(path))==digest,path
        online=[json.loads(s) for s in (root/'online-input.jsonl').read_text().splitlines()]
        for row in online:assert not ({'correct','label_basis','seconds','status','passed'}&set(row)),row['id']
        jobs=[load(p) for p in (root/'jobs').glob('*.json')]
        assert len(jobs)==protocol['expected_jobs']
        assert len({(r['defect'],r['budget'],r['arm']) for r in jobs})==len(jobs)
        clean=[load(root/'cleanup'/(r['key']+'.json')) for r in jobs]
        assert all(r['status']=='removed' for r in clean)
        deadline=[];fresh=defaultdict(list);features=[]
        service=Path(protocol.get('shared_feature_service_root',root))
        for r in jobs:
            pids.add(r['worker_pid'])
            if r['returned_id']:assert r['decision_seconds']<=r['budget']
            if r['decision_overshoot_seconds']>.05:
                deadline.append({k:r[k] for k in ('key','status','returned_id','decision_seconds','decision_overshoot_seconds')})
            fp=service/'features'/(r['key']+'.json')
            if fp.exists():
                f=load(fp);features.append(f)
                if f['ok']:fresh[(r['defect'],r['mode'])].append(f)
        # Schema-independent comparison of shared numeric score arrays when present.
        differences=[];mechanism=[]
        for (bug,mode),fs in fresh.items():
            assert all(f['ids']==fs[0]['ids'] for f in fs),(bug,mode)
            f=fs[0];p=np.asarray(f['p']);u=np.asarray(f['u']);ids=np.asarray(f['ids'])
            baseline=np.argsort(-p,kind='stable')
            for remaining in (1.,.5,.1):
                order=np.argsort(-(p+.5*remaining*u),kind='stable')
                mechanism.append(dict(defect=bug,mode=mode,remaining_budget_fraction=remaining,
                    changed_top1=bool(order[0]!=baseline[0]),changed_order_positions=int(np.sum(order!=baseline)),
                    top5_overlap=len(set(order[:5])&set(baseline[:5])),candidates=len(p),
                    mean_top1=str(ids[baseline[0]]),uncertainty_top1=str(ids[order[0]])))
            if len(fs)<2:continue
            for key in ('p','u'):
                if all(key in f for f in fs):
                    arrays=[np.asarray(f[key],dtype=float) for f in fs]
                    if all(a.shape==arrays[0].shape for a in arrays):
                        differences.append(dict(defect=bug,mode=mode,field=key,repeats=len(fs),max_absolute_difference=max(float(np.max(np.abs(a-arrays[0]))) for a in arrays)))
        item=dict(root=str(root),completed_jobs=len(jobs),protocol_hash_unchanged=True,execution_source_and_dependency_hashes_unchanged=True,
                  no_correctness_or_historical_timing_fields_in_online_input=True,no_late_return_accepted=True,
                  cleanups_removed=len(clean),deadline_overshoot_above_50ms=deadline,
                  feature_responses=len(features),fresh_score_repeat_comparisons=differences,
                  infrastructure_errors=report['infrastructure_attempts'],historical_outcome_anomalies=report['anomalies'])
        save(root/'analysis/final-integrity-audit.json',item);result.append(item)
        paired_orders=[];lookup={(r['defect'],r['budget'],r['arm']):r for r in jobs}
        for bug in protocol['defects']:
            for budget in protocol['budgets']:
                for family in ('last','fusion5'):
                    a,b=[lookup[bug,budget,family+'_'+suffix] for suffix in ('mean','uncertainty')]
                    streams=[[json.loads(s) for s in Path(r['events_path']).read_text().splitlines()] for r in (a,b)]
                    orders=[[e['id'] for e in es if e.get('event')=='candidate_start'] for es in streams]
                    common=0
                    for left,right in zip(*orders):
                        if left!=right:break
                        common+=1
                    paired_orders.append(dict(defect=bug,budget=budget,family=family,
                        shared_starting_prefix_length=common,mean_started=len(orders[0]),uncertainty_started=len(orders[1]),
                        comparable_common_length=min(map(len,orders)),same_returned_candidate=a['returned_id']==b['returned_id'],
                        mean_returned_id=a['returned_id'],uncertainty_returned_id=b['returned_id'],
                        mean_decision_seconds=a['decision_seconds'],uncertainty_decision_seconds=b['decision_seconds']))
        save(root/'analysis/uncertainty-mechanism.json',dict(
            scope='Post-run explanation only; fixed full-pool snapshots at remaining fractions do not substitute for dynamic actual orders.',
            static_priority_comparisons=mechanism,actual_paired_attempt_orders=paired_orders))
    # Worker starts its own process group; all Java children inherit that group.
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            body=path.read_text().split(') ',1)[1].split();state,pgrp=body[0],int(body[2])
            if pgrp in pids and state!='Z':orphans.append(dict(pid=int(path.parent.name),pgrp=pgrp,state=state))
        except (OSError,ValueError,IndexError):continue
    assert not orphans,orphans
    gpu_pid=load(roots[0]/'gpu-1-ready.json')['pid'];process=Path(f'/proc/{gpu_pid}/cmdline')
    owned_service_alive=process.exists() and str(roots[0]/'code/live_e2e_features.py').encode() in process.read_bytes()
    assert not owned_service_alive,'Timing GPU service has not released its memory'
    final=dict(completed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),cohorts=result,
               orphan_job_processes=orphans,owned_gpu_service_stopped=True,physical_timing_gpu=1,
               interpretation='Deadline overshoots are retained. No late result was accepted; scheduling delay cause cannot be established from these logs alone.')
    save(roots[0]/'analysis/final-round-audit.json',final)
    arms=['generation','last_mean','last_uncertainty','fusion5_mean','fusion5_uncertainty']
    names=['Generation','Last / mean','Last / uncertainty','5 prefixes / mean','5 prefixes / uncertainty']
    fig,axes=plt.subplots(1,2,figsize=(13,4.5),layout='constrained')
    for ax,report,title in zip(axes,reports,['Blind timing cohort (24 defects)','Known-repairable diagnostic (18 defects)']):
        lookup={(r['budget'],r['arm']):r for r in report['by_budget_arm']};x=np.arange(len(arms));width=.34
        for offset,budget,color in [(-.5,120,'#3172AE'),(.5,240,'#DF923C')]:
            counts=[lookup[budget,a]['known_correct'] for a in arms]
            bars=ax.bar(x+offset*width,counts,width,label=f'{budget} s admitted budget',color=color)
            ax.bar_label(bars,padding=3,fontsize=9)
        ax.set_xticks(x,names,rotation=30,ha='right');ax.set_title(title);ax.set_ylabel('Known-correct repairs')
        ax.set_ylim(0,max(2,max(r['known_correct'] for r in report['by_budget_arm'])+2));ax.yaxis.get_major_locator().set_params(integer=True)
        ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
    axes[0].legend(fontsize=8)
    fig.suptitle('Fresh GPU encoding + actual checkout, compilation and testing\nDevelopment replication; fixed candidate pools; unknown correctness excluded',fontsize=12)
    for extension in ('png','svg','pdf'):fig.savefig(roots[0]/'analysis'/('real-timing-correctness.'+extension),dpi=170)
    plt.close(fig)
    print(json.dumps(dict(cohort_jobs=[r['completed_jobs'] for r in result],orphans=len(orphans),gpu_service_stopped=True,
                         deadline_overshoots=[len(r['deadline_overshoot_above_50ms']) for r in result])),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('base',type=Path);run(p.parse_args().base)
