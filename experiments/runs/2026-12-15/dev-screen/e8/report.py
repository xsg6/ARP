"""E8 locked post-run assessment. No new decisions are executed."""
import sys,math,json
from collections import Counter
from feedback import D,G,M,P,L,CAPS,REF,take,read,sha,save,project,AFTER
def sumof(rr,ids,key):
    return math.fsum(rr[b][key] or 0 for b in ids)
def aggregate(rr,ids):
    return dict(n=len(ids),spent=sumof(rr,ids,'spent'),done=sum(rr[b]['done'] for b in ids),
                skipped=sum(len(rr[b]['skips']) for b in ids),
                known=sum(rr[b]['known']>0 for b in ids),passed=sum(rr[b]['plausible']>0 for b in ids),
                first=sumof(rr,ids,'capped'),den=sum(rr[b]['capped']!=None for b in ids),
                interrupted=sum(rr[b]['interrupted'] is not None for b in ids))
def compare(a,b,ids,plans):
    seconds=[b[k]['spent']-a[k]['spent'] for k in ids]
    total=math.fsum(seconds)
    lost={field:[k for k in ids if b[k][field] and not a[k][field]] for field in ('known','plausible')}
    by_layer={l:math.fsum(x for k,x in zip(ids,seconds) if plans[k]['layer']==l) for l in L}
    omit={p:math.fsum(x for k,x in zip(ids,seconds) if project(k)!=p) for p in P}
    loo=[total-x for x in seconds]
    return dict(saved=total,delete_one=min(loo),omit=omit,layer=by_layer,lost=lost,
                faster=sum(x>0 for x in seconds),slower=sum(x<0 for x in seconds),
                stable=not any(lost.values()) and min(total,min(loo),min(omit.values()))>0),[seconds,loo]
def audits(rr,old,m,plans,g,events,files):
    lines=[];removed=[];conflicts=[]
    for b,r in rr.items():
        p=plans[b];indices=p['order'];group=p['arms'][m]['groups'];ev=events[b]
        audit=files['e6/membership.json'][b]['data'][g]['audit']
        source={tuple(sorted((i,j))):v for i,j,v in audit['pairs']}
        before=dict(old[m][b]['skips']);now=dict(r['skips'])
        for i,j in r['skips']:
            assert i in indices and j in indices and indices.index(j)<indices.index(i)
            assert ev[j][1] in ('compile_failed','tests_failed') and group[i]==group[j]
            change='new' if i not in before else ('same' if j==before[i] else 'changed')
            w=source.get(tuple(sorted((i,j))),'outside')
            if m=='win':assert w!='outside'
            lines.append([b,i,j,change,before.get(i),w,ev[i][1],ev[j][1],ev[i][2],ev[i][0],p['layer']])
        removed.extend([b,i,j] for i,j in before.items() if i not in now)
        for n,i in enumerate(indices):
            for j in indices[n+1:]:
                if group[i]==group[j] and ev[i][1]!=ev[j][1]:conflicts.append([b,i,j,ev[i][1],ev[j][1]])
    return dict(lines=lines,removed=removed,conflicts=conflicts),dict(
        changes=Counter(x[3] for x in lines),no_longer=len(removed),sources=Counter(x[5] for x in lines),
        outcome=Counter(x[6] for x in lines),conflicts=len(conflicts),
        mismatches=sum(x[6]!=x[7] for x in lines),
        harm=[x[:3] for x in lines if x[6]=='passed' or x[8]==1],
        gross=math.fsum(x[9] for x in lines))
def extras(rr,plans):
    result={}
    for b in plans:
        left=dict(rr['win'][b]['skips']);right=dict(rr['lex'][b]['skips'])
        if left!=right:
            result[b]=dict(layer=plans[b]['layer'],win_only=sorted(left.keys()-right.keys()),
                lex_only=sorted(right.keys()-left.keys()),changed=[[i,left[i],right[i]] for i in sorted(left.keys()&right.keys()) if left[i]!=right[i]],
                saved=rr['lex'][b]['spent']-rr['win'][b]['spent'])
    return result
def assess(g,files):
    plans=read(D/(g+'_plans.json'));ids=list(plans);ev=files['e1/'+g+'_events.json']
    split={'total':ids}
    split.update({k:[b for b in ids if project(b)==k] for k in P})
    split.update({k:[b for b in ids if plans[b]['layer']==k] for k in L})
    costs={}
    for key,bugs in split.items():
        costs[key]=dict(n=len(bugs),pool=sum(plans[b]['n'] for b in bugs),
            static=sum(len(plans[b]['static']) for b in bugs),syntax=sum(len(plans[b]['syntax']) for b in bugs),
            remaining=sum(len(plans[b]['order']) for b in bugs),baseline=math.fsum(plans[b]['all_prep'] for b in bugs),
            prep={m:math.fsum(plans[b]['arms'][m]['prep'] for b in bugs) for m in M})
    result={};detail={};checks={}
    for c in CAPS:
        old=files['e5/'+g+'_'+c+'.json']
        ref=files['e7/'+g+'_'+c+'.json']['all']
        rr=read(D/(g+'_'+c+'.json'))
        rr.update(all=ref,prior_win=old['win'],cheap=old['cheap'])
        metrics={m:{k:aggregate(rows,bugs) for k,bugs in split.items()} for m,rows in rr.items()}
        check={};pairs={};safety={};data={}
        for m in M:
            check[m],safety[m]=audits(rr[m],old,m,plans,g,ev,files)
            safety[m]['online_ns']=sum(x['decision_ns'] for x in rr[m].values())
            safety[m]['rank_changes']=[b for b in ids if rr[m][b]['known']!=ref[b]['known']]
            pairs[m]={};data[m]={}
            for k in M+REF:
                if k==m:continue
                pairs[m][k],data[m][k]=compare(rr[m],rr[k],ids,plans)
        result[c]=dict(metrics=metrics,safety=safety,paired=pairs,vs_lex=extras(rr,plans))
        detail[c]=data;checks[c]=check
    save(g+'_pairs',dict(ids=ids,data=detail))
    save(g+'_audit',checks)
    passes={m:all(not result[c]['safety'][m]['harm'] for c in CAPS) and
              all(result[c]['paired'][m]['all']['stable'] for c in CAPS[:2]) for m in M}
    additional=passes['win'] and all(result[c]['paired']['win'][k]['stable'] and
        result[c]['paired']['win'][k]['layer']['ok']>0 for c in CAPS[:2] for k in ('lex','light32','multi'))
    return dict(cost=costs,budgets=result,screen=passes,increment=additional)
def main():
    assert __debug__
    run=read(D/'run.json')
    for k,h in run['artifacts'].items():assert sha(D/k)==h
    lock=read(D/'lock.json')
    assert sha(D/'report.py')==lock['report'] and sha(D/'feedback.py')==lock['script']
    assert lock['after']==AFTER
    files={k:take(k,AFTER) for k in AFTER}
    res={g:assess(g,files) for g in G}
    status=dict(general=all(z['screen']['lex'] for z in res.values()),
                window_increment=all(z['increment'] for z in res.values()))
    save('summary',dict(run_id=run['run_id'],screen=status,generators=res))
    print('E8 screen',status)
if __name__=='__main__':main()
