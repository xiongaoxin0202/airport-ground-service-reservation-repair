"""Observable flight-aggregated marginal lateness dispatch (M8).

Only public candidate reservation plans, nominal remaining critical paths and
deadlines enter the score.  The displacement calculation is an exact two-plan
translation, but its terminal-lateness interpretation remains a local surrogate.
"""
from __future__ import annotations
from collections import defaultdict
import numpy as np
from .cred import BASE_COLUMNS, DispatchPolicy, minimum_translation


def flight_lateness_externalities(proposals):
    """Aggregate ready-task delay by a maximum within each affected flight.

    The earliest projected nominal finish is selected across a task's vehicle
    alternatives.  Parallel tasks from the same aircraft are then combined by
    max, so two delayed branches cannot count one aircraft's delay twice.
    """
    tasks=defaultdict(list)
    for i,p in enumerate(proposals):tasks[p['task_id']].append(i)
    flight_tasks=defaultdict(list)
    finish={};deadline={}
    for task,indices in tasks.items():
        p=proposals[indices[0]]
        flight_tasks[p['flight_id']].append(task)
        finish[task]=min(proposals[i]['service_start']+proposals[i]['critical_remaining'] for i in indices)
        deadline[p['flight_id']]=p['deadline']
    baseline={f:max(finish[t] for t in tt) for f,tt in flight_tasks.items()}
    out=np.zeros(len(proposals),float)
    for i,a in enumerate(proposals):
        for flight,tt in flight_tasks.items():
            if flight==a['flight_id']:continue
            shifted=[]
            for task in tt:
                shifted.append(min(proposals[j]['service_start']+proposals[j]['critical_remaining']+
                                   minimum_translation(a,proposals[j]) for j in tasks[task]))
            new=max(shifted);old=baseline[flight];due=deadline[flight]
            out[i]+=max(0.,new-due)-max(0.,old-due)
    return out/(3600.*max(1,len(flight_tasks)-1))


class AdaptiveDispatchPolicy:
    """Learned linear priority plus flight-level marginal reservation cost.

    No actual unfinished service duration or future outage is observed.  All
    coefficients are selected before the independent test matrix is opened.
    """
    def __init__(self,spec=None):
        spec=spec or {}
        self.kind=spec.get('kind','flight_marginal')
        self.weights=np.asarray(spec.get('weights',[1.,.5,.5,.1,2.,.5,1.,.5]),float)
        self.calls=0
    def __call__(self,features,context):
        f=np.asarray(features,float);self.calls+=1
        p=context['proposals']
        # Additional observable feature: projected nominal terminal lateness,
        # including the admitted route's waiting/travel rather than clock only.
        late=np.array([max(0.,q['service_start']+q['critical_remaining']-q['deadline'])/3600. for q in p])
        base=f[:,BASE_COLUMNS]@self.weights[:6]
        base+=self.weights[7]*late
        if self.kind=='flight_marginal_noext':return base
        if self.kind!='flight_marginal':raise ValueError(self.kind)
        ext=flight_lateness_externalities(p)
        return base-self.weights[6]*ext


def policy_from_spec(spec):
    if isinstance(spec,dict) and str(spec.get('kind','')).startswith('flight_marginal'):
        return AdaptiveDispatchPolicy(spec)
    if isinstance(spec,str):return DispatchPolicy(spec)
    return DispatchPolicy(spec['kind'],spec.get('weights'))
