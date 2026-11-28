"""Observable counterfactual reservation-displacement dispatch.

The exact quantity below is earliest translation of a fixed reservation plan
around one inserted plan. Its link to final flight delay is a hypothesis.
"""
from __future__ import annotations
from collections import defaultdict
import math
import numpy as np

BASE_COLUMNS = [8, 2, 3, 4, 9, 6]
DEFAULT_WEIGHTS = [4., 1., .5, .5, 1., .5, 1.]

def minimum_translation(inserted, displaced, *, include_equipment=True):
    """Earliest nonnegative integer translation of half-open reservations.

    Each shared-resource pair forbids (a.start-b.end, a.end-b.start).
    Endpoints touch safely. All supplied endpoints are integer seconds.
    """
    groups = defaultdict(list)
    for x in inserted.get('road_reservations', [])+inserted.get('stand_reservations', []):
        groups[x['resource_id']].append(x)
    forbidden=[]
    for b in displaced.get('road_reservations', [])+displaced.get('stand_reservations', []):
        for a in groups.get(b['resource_id'], []):
            lo,hi=a['start']-b['end'],a['end']-b['start']
            if hi>0: forbidden.append((lo,hi))
    if include_equipment and (inserted['vehicle_id']==displaced['vehicle_id']
                              or inserted['crew_id']==displaced['crew_id']):
        a0=inserted.get('dispatch_time',inserted.get('now',0))
        b0=displaced.get('dispatch_time',displaced.get('now',0))
        forbidden.append((a0-displaced['service_end'],inserted['service_end']-b0))
    shift=0
    for lo,hi in sorted(forbidden):
        if lo<shift<hi: shift=hi
        elif lo>=shift: break
    return float(shift)

def externalities(proposals, now, *, weighted=True, include_equipment=True):
    proposals=[{**p,'dispatch_time':now} for p in proposals]
    tasks=defaultdict(list)
    for j,p in enumerate(proposals): tasks[p['task_id']].append(j)
    totals=np.zeros(len(proposals))
    for i,a in enumerate(proposals):
        for task,indices in tasks.items():
            b=proposals[indices[0]]
            if task==a['task_id'] or b['flight_id']==a['flight_id']: continue
            shift=min(minimum_translation(a,proposals[j],include_equipment=include_equipment)
                      for j in indices)
            remaining=b.get('critical_remaining',b.get('nominal_remaining_seconds',0))
            slack=b['deadline']-now-remaining
            urgency=1.+math.exp(-max(0.,slack)/1800.) if weighted else 1.
            totals[i]+=urgency*shift
    return totals/max(1,len(tasks)-1)/3600.

class DispatchPolicy:
    def __init__(self,kind='cred',weights=None):
        self.kind=kind
        self.weights=np.asarray(DEFAULT_WEIGHTS if weights is None else weights,float)
        self.calls=0
        self.externality_seconds=0.
    def __call__(self,features,context):
        f=np.asarray(features)
        self.calls+=1
        if self.kind=='FIFO': return f[:,2]
        if self.kind=='EDD': return f[:,1]+.05*f[:,3]
        if self.kind=='NEAREST': return f[:,3]+.02*f[:,2]
        if self.kind=='CRITICAL': return f[:,8]+.25*f[:,2]+.25*f[:,9]
        base=f[:,BASE_COLUMNS]
        if self.kind=='no_externality': return base@self.weights[:6]
        proposals=context.get('proposals')
        if proposals is None: raise ValueError('CRED requires observable M6 proposal context')
        ext=externalities(proposals,context['time'],weighted=self.kind!='unweighted',
                          include_equipment=self.kind!='road_only')
        self.externality_seconds+=float(ext.sum()*3600.)
        return base@self.weights[:6]-self.weights[6]*ext

def policy_from_spec(spec):
    if isinstance(spec,str): return DispatchPolicy(spec)
    return DispatchPolicy(spec['kind'],spec.get('weights'))
