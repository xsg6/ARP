from common import *
from collections import Counter
import numpy as np

def main():
    data=rows();byid={r['id']:r for r in data};spec=read(ROOT/'protocol.json');cohort=set(spec['live']['cohort'])
    positives={r['id'] for r in data if r['defect'] in cohort and r['correct']==1}
    repairable={r['defect'] for r in data if r['id'] in positives}
    jobs=[read(p) for p in (ROOT/'live/jobs').glob('*.json')]
    summary=dict(utc=utc(),expected=read(ROOT/'live/job-plan.json')['count'],finished=len(jobs),statuses=dict(Counter(j['status'] for j in jobs)),exploratory=True,known_correct_denominator=len(positives),known_repairable_denominator=len(repairable),methods={},paired=[])
    for method in spec['methods']:
        jj=[j for j in jobs if j['job']['method']==method]
        s=dict(jobs=len(jj),completed=sum(j['status']=='completed' for j in jj),seconds_including_retries=sum(j['total_elapsed_seconds'] for j in jj),retry_count=sum(j['retry_count'] for j in jj),candidate_statuses=dict(Counter(a['status'] for j in jj for a in j['attempts'])),repetitions=[])
        for rep in [0,1]:
            rr=[j for j in jj if j['job']['repetition']==rep]
            selected={i for j in rr for i in j.get('selected_ids',[])}
            passed={a['id'] for j in rr for a in j['attempts'] if a['status']=='passed'}
            done={j['job']['defect'] for j in rr if j['status']=='completed'}
            observed_positive={i for i in positives if byid[i]['defect'] in done}
            s['repetitions'].append(dict(repetition=rep,completed_defects=len(done),selected_known_correct=len(selected & positives),fresh_known_correct_passed=len(passed & positives),fresh_unknown_passed=sum(byid[i]['correct'] is None for i in passed),retained_defects=len({byid[i]['defect'] for i in selected & positives}),observed_known_correct_denominator=len(observed_positive),full_cohort_retention=len(selected & positives)/len(positives) if len(done)==len(cohort) else None))
        summary['methods'][method]=s
    for method in spec['methods']:
        if method=='generation':continue
        indexed={(j['job']['defect'],j['job']['repetition'],j['job']['method']):j for j in jobs}
        for label,bugs in [('all_target',cohort),('known_repairable',repairable)]:
            pairs=[]
            for bug in sorted(bugs):
                block=[indexed.get((bug,r,m)) for r in [0,1] for m in ['generation',method]]
                if not all(j and j['status']=='completed' for j in block):continue
                base=(block[0]['total_elapsed_seconds']+block[2]['total_elapsed_seconds'])/2
                new=(block[1]['total_elapsed_seconds']+block[3]['total_elapsed_seconds'])/2
                pairs.append(dict(defect=bug,generation=base,method=new,difference=new-base))
            d=np.array([p['difference'] for p in pairs]);base=sum(p['generation'] for p in pairs);new=sum(p['method'] for p in pairs)
            ci=np.quantile(np.random.default_rng(20261209).choice(d,(3000,len(d))).mean(1),[.025,.975]).tolist() if len(d) else None
            summary['paired'].append(dict(method=method,stratum=label,paired_defects=len(pairs),expected_defects=len(bugs),complete=len(pairs)==len(bugs),mean_difference=float(d.mean()) if len(d) else None,descriptive95=ci,seconds_reduction=1-new/base if base else None,pairs=pairs))
    save(ROOT/'summary.json',summary)

if __name__=='__main__':main()
