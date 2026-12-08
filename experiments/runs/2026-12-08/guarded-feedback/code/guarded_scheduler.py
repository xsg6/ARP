"""Observable-failure scheduling with bounded rank deviation and stage-cost updates.

The guard is an ordering constraint, NOT a wall-clock safety or recall guarantee.
"""
import math
import numpy as np
from scipy.special import log_ndtr

POLICIES = {
    'mean': {},
    'bonus': {'beta': .5},
    'feedback': {'feedback': True},
    'consensus_feedback': {'feedback': True, 'consensus': True},
    'guard_feedback': {'feedback': True, 'guard': True},
    'deadline_static': {'deadline': True},
    'deadline_online': {'deadline': True, 'online': True},
    'feedback_deadline_static': {'feedback': True, 'deadline': True},
    'feedback_deadline_online': {'feedback': True, 'deadline': True, 'online': True},
    'guard_feedback_deadline_online': {'feedback': True, 'guard': True, 'deadline': True, 'online': True},
    'consensus_guard_feedback_deadline_online': {'feedback': True, 'consensus': True, 'guard': True, 'deadline': True, 'online': True},
    'guard_deadline_online': {'guard': True, 'deadline': True, 'online': True},
}

def kernels(x, h, widths=(1536,3584)):
    def normal(z):return z/np.maximum(np.linalg.norm(z,axis=-1,keepdims=True),1e-12)
    blocks=[x[:,-768:]];offset=0
    for width in widths:
        blocks.append(h[:,[1,3,5,7,9],offset:offset+width].mean(1));offset+=width
    blocks=[normal(z-z.mean(0)) for z in blocks]
    joined=normal(np.concatenate(blocks,axis=1))
    semantic=np.maximum(0,np.clip(joined@joined.T,-1,1))**2
    # Lower envelope of three similarities: a heuristic agreement filter, not a confidence bound.
    consensus=np.minimum.reduce([np.maximum(0,np.clip(z@z.T,-1,1))**2 for z in blocks])
    return semantic,consensus

def cost_features(rows):
    return np.asarray([[np.log1p(len(r['patch'])),np.log1p(len(r['original'])),np.log1p(len(r['buggy_context'])),
        np.log1p(r['n_tests']),np.log1p(r['patch'].count('\n')+1),float(r['gen_score'])] for r in rows])

def predict_cost(rows, artifact):
    project=rows[0]['project'];model=artifact['by_held_project'][project]
    assert all(r['project']==project for r in rows)
    x=cost_features(rows);columns=[]
    for m in model['stages']:
        z=(x-np.asarray(m['mean']))/np.asarray(m['scale'])
        columns.append(np.exp(np.clip(z@np.asarray(m['coef'])+m['intercept'],-6,12)))
    # checkout, failed compilation, successful compilation, tests
    return np.column_stack(columns),np.full(len(rows),model['sigma'])

class Scheduler:
    def __init__(self,p,u,stages,sigma,kernel,policy):
        self.p=np.asarray(p);self.u=np.asarray(u);self.stages=np.asarray(stages)
        self.sigma=np.asarray(sigma);self.kernel=kernel;self.policy=POLICIES[policy]
        self.available=np.ones(len(p),dtype=bool);self.failures=[[],[]]
        self.scales=np.ones(4);self.sums=np.zeros(4);self.counts=np.zeros(4)
        self.last_deviation=False;self.last_selection=None

    def priorities(self,remaining,budget):
        p=self.p.copy()+self.policy.get('beta',0)*remaining/budget*self.u
        priority=np.log(np.maximum(p,1e-30))
        if self.policy.get('feedback'):
            for failures in self.failures:
                if failures:priority-=math.log(2)*self.kernel[:,failures].max(axis=1)
        if self.policy.get('deadline'):
            cost=(self.stages*self.scales)[:,[0,2,3]].sum(axis=1)
            priority+=log_ndtr((math.log(max(remaining,1e-9))-np.log(np.maximum(cost,1e-9)))/self.sigma)
        return priority

    def select(self,remaining,budget):
        ids=np.flatnonzero(self.available);baseline=int(ids[np.argmax(self.p[ids])])
        scores=self.priorities(remaining,budget);proposed=int(ids[np.argmax(scores[ids])])
        forced=bool(self.policy.get('guard') and self.last_deviation)
        chosen=baseline if forced else proposed
        decision=dict(index=chosen,baseline_index=baseline,proposed_index=proposed,forced_baseline=forced,
            deviated=chosen!=baseline,priority=float(scores[chosen]),remaining=remaining,
            stage_scales=self.scales.tolist(),observed_failures=[len(v) for v in self.failures])
        self.last_deviation=chosen!=baseline;self.available[chosen]=False;self.last_selection=chosen
        return chosen,decision

    def observe(self,index,status,observed_stages):
        assert index==self.last_selection,'Only the most recently executed action may be observed'
        if status=='compile_failed':self.failures[0].append(index)
        elif status=='tests_failed':self.failures[1].append(index)
        if not self.policy.get('online'):return
        if status not in ('compile_failed','tests_failed','passed'):return
        successful_compile=status!='compile_failed'
        pairs=[(0,observed_stages[0]),(2 if successful_compile else 1,observed_stages[1])]
        if successful_compile:pairs.append((3,observed_stages[2]))
        for component,value in pairs:
            if value<=0:continue
            self.counts[component]+=1
            self.sums[component]+=float(np.clip(np.log(value/self.stages[index,component]),-3,3))
            self.scales[component]=np.exp(self.sums[component]/(4+self.counts[component]))
