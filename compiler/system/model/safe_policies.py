"""Bounded incumbent-preserving reservation insertion for safe apron dispatch.

Only public candidate plans enter the surrogate. A complete incumbent ready-set
schedule is retained, so the returned surrogate never exceeds that incumbent.
This is not a guarantee for final stochastic airport delay. Future routes for
reused vehicles and unready tasks are not recomputed in this fixed-plan proxy.
The engine independently admits the selected first action against full geometry.
"""
from __future__ import annotations
from collections import defaultdict
import hashlib,math,random,time

NAMES=('FIFO','EDD','CRITICAL','NEAREST','PORTFOLIO','BEAM_INSERT','RANDOM_INSERT')

def _number(p,*keys,default=0.):
    for key in keys:
        if p.get(key) is not None:return float(p[key])
    return float(default)

def spatial_reservations(segments,cell_m):
    """Conservative public space-time occupancy; exact admission stays separate."""
    grouped=defaultdict(list)
    if cell_m<=0:return ()
    for segment in segments:
        points=segment.get('polygon',())
        if not points:continue
        xs=[p[0] for p in points];zs=[p[1] for p in points]
        for x in range(math.floor(min(xs)/cell_m),math.floor(max(xs)/cell_m)+1):
            for z in range(math.floor(min(zs)/cell_m),math.floor(max(zs)/cell_m)+1):
                grouped[f'body-cell:{x}:{z}'].append((float(segment['start']),float(segment['end'])))
    result=[]
    for key,intervals in sorted(grouped.items()):
        merged=[]
        for lo,hi in sorted(intervals):
            if merged and lo<=merged[-1][1]:merged[-1]=(merged[-1][0],max(hi,merged[-1][1]))
            else:merged.append((lo,hi))
        result.extend((key,lo,hi) for lo,hi in merged)
    return tuple(result)

def _reservations(p,cell_m=20.):
    raw=p.get('reservations')
    if raw is None:raw=p.get('road_reservations',[])+p.get('stand_reservations',[])
    out=[]
    for r in raw:
        lo,hi=float(r['start']),float(r['end'])
        if hi>lo:out.append((str(r['resource_id']),lo,hi))
    departure=_number(p,'departure_time','dispatch_time','now')
    end=_number(p,'completion_time','planned_service_end','service_end',default=departure)
    if end>departure:
        for field in ('vehicle_id','crew_id'):
            if p.get(field) is not None:out.append((field+':'+str(p[field]),departure,end))
    out.extend(spatial_reservations(p.get('physical_segments',()),cell_m))
    return tuple(out)

def earliest_shift(plan,calendar,initial=0.):
    """Exact earliest integer translation around a fixed interval calendar.

    Shared half-open intervals forbid open translation intervals. Endpoint
    contact is admitted. This routine depends on neither solver ordering nor
    measured wall time, and therefore keeps serial/thread choices identical.
    """
    forbidden=[]
    for key,lo,hi in plan:
        for a,b in calendar.get(key,()):
            if b-lo>initial:forbidden.append((a-hi,b-lo))
    shift=float(initial)
    for lo,hi in sorted(forbidden):
        if lo<shift<hi:shift=float(math.ceil(hi))
        elif lo>=shift:break
    return shift

def _rule_key(p,name,now):
    own=str(p.get('id',p.get('task_id',''))),str(p.get('vehicle_id',''))
    service=_number(p,'service_start',default=now)
    cp=_number(p,'critical_remaining','nominal_duration',default=0)
    due=_number(p,'deadline',default=now+3600)
    wait=_number(p,'ready_time','released_at',default=now)
    distance=_number(p,'distance_m')
    if name=='FIFO':return(wait,service,due,own)
    if name=='EDD':return(due,service,distance,own)
    if name=='CRITICAL':return(due-service-cp,service,distance,own)
    if name=='NEAREST':return(distance,service,due,own)
    raise ValueError(name)

class SafeInsertionPolicy:
    def __init__(self,name='BEAM_INSERT',*,evaluations=32,beam_width=4,max_ready_tasks=12,flow_weight=.10,spatial_cell_m=20.):
        if name not in NAMES:raise ValueError('Unknown safe policy '+str(name))
        if evaluations<4 or beam_width<1 or max_ready_tasks<1:raise ValueError('Invalid search budget')
        self.kind=name;self.name=name;self.evaluations=int(evaluations);self.beam_width=int(beam_width)
        self.max_ready_tasks=int(max_ready_tasks);self.flow_weight=float(flow_weight)
        self.spatial_cell_m=float(spatial_cell_m)
        self.calls=0;self.search_evaluations=0;self.surrogate_violations=0;self.total_seconds=0.;self.last={}

    def choose(self,candidates,context):
        if not candidates:raise ValueError('Cannot select from empty candidate list')
        started=time.perf_counter();self.calls+=1
        now=float(context.get('now',context.get('time',0.)))
        if self.kind in NAMES[:4]:
            answer=min(range(len(candidates)),key=lambda i:_rule_key(candidates[i],self.kind,now))
            self.total_seconds+=time.perf_counter()-started;return answer
        # Bounded pool is fixed by the same public critical-slack ordering for
        # every searched method. No held-out outcome affects pool membership.
        groups=defaultdict(list)
        for index,p in enumerate(candidates):groups[str(p['task_id'])].append(index)
        all_ready_tasks=len(groups)
        tasks=sorted(groups,key=lambda task:min(_rule_key(candidates[i],'CRITICAL',now) for i in groups[task]))[:self.max_ready_tasks]
        groups={task:tuple(groups[task]) for task in tasks};taskset=set(tasks)
        plans={i:_reservations(candidates[i],self.spatial_cell_m) for task in tasks for i in groups[task]}
        call=context.get('pairwise_translation');deadline={}
        initial_calendar=defaultdict(list)
        for reservation in context.get('calendar_reservations',()):
            initial_calendar[str(reservation['resource_id'])].append((float(reservation['start']),float(reservation['end'])))
        for key,lo,hi in spatial_reservations(context.get('physical_calendar',()),self.spatial_cell_m):
            initial_calendar[key].append((lo,hi))
        for task in tasks:
            p=candidates[groups[task][0]];deadline[str(p['flight_id'])]=_number(p,'deadline',default=now+3600)
        evaluated={};evaluations=0;translation_cache={};translation_hits=0

        def physical_plan(p,shift):
            return dict(p,physical_segments=[dict(segment,start=float(segment['start'])+shift,end=float(segment['end'])+shift)
                for segment in p.get('physical_segments',())])

        def pair_shift(first,first_shift,second,second_shift):
            nonlocal translation_hits
            key=(first['id'],first_shift,second['id'],second_shift)
            if key in translation_cache:translation_hits+=1;return translation_cache[key]
            answer=float(call(physical_plan(first,first_shift),physical_plan(second,second_shift)))
            translation_cache[key]=answer;return answer

        def project(order):
            calendar=defaultdict(list,{k:list(v) for k,v in initial_calendar.items()});finish=defaultdict(float);sum_completion=distance=0.;steps=[]
            for index in order:
                p=candidates[index];shift=earliest_shift(plans[index],calendar)
                # Optional geometry callback is restricted to public planned
                # segments. Recheck interval conflicts after any physical shift.
                if call is not None:
                    for _ in range(128):
                        extra=max([pair_shift(a,a_shift,p,shift) for a,a_shift in steps] or [0.])
                        new=earliest_shift(plans[index],calendar,shift+max(0.,extra))
                        if new==shift:break
                        shift=new
                    else:raise RuntimeError('Public insertion geometry did not converge')
                for key,lo,hi in plans[index]:calendar[key].append((lo+shift,hi+shift))
                terminal=_number(p,'service_start',default=now)+shift+_number(p,'critical_remaining','nominal_duration')
                flight=str(p['flight_id']);finish[flight]=max(finish[flight],terminal)
                sum_completion+=_number(p,'service_end','planned_service_end',default=terminal)+shift-now
                distance+=_number(p,'distance_m');steps.append((p,shift))
            late=sum(max(0.,t-deadline[f]) for f,t in finish.items())
            horizon=float(context.get('horizon_seconds',math.inf))
            misses=sum(t>horizon for t in finish.values())
            cost=(misses,late+self.flow_weight*sum_completion,max(finish.values(),default=now),distance)
            return cost,finish

        def complete(prefix,rule='CRITICAL'):
            order=list(prefix);done={str(candidates[i]['task_id']) for i in order}
            remaining=sorted((t for t in tasks if t not in done),key=lambda t:min(_rule_key(candidates[i],rule,now) for i in groups[t]))
            for task in remaining:
                # Only the bounded prefix is searched. The tail uses a fixed
                # priority order, optimizing the vehicle alternative for its
                # next task; this keeps decision cost predictable.
                scored=[]
                for i in groups[task]:
                    trial,_=project(tuple(order)+(i,));scored.append((trial,_rule_key(candidates[i],rule,now),i))
                index=min(scored)[2]
                order.append(index);done.add(str(candidates[index]['task_id']))
            return tuple(order)

        def evaluate(order):
            nonlocal evaluations
            order=tuple(order)
            if order not in evaluated:
                cost,finish=project(order);evaluated[order]=(cost,finish);evaluations+=1
            return evaluated[order][0]

        # Four independently constructed complete incumbents; baseline
        # PORTFOLIO and both search methods share exactly these candidates.
        incumbents=[]
        for rule in NAMES[:4]:
            order=tuple(min(groups[t],key=lambda i:_rule_key(candidates[i],rule,now)) for t in sorted(tasks,key=lambda t:min(_rule_key(candidates[i],rule,now) for i in groups[t])))
            incumbents.append(order);evaluate(order)
        baseline=min(incumbents,key=lambda order:(evaluated[order][0],order))
        best=baseline
        if self.kind=='RANDOM_INSERT':
            material=str((now,[(p.get('id'),p['task_id'],p.get('vehicle_id')) for p in candidates])).encode()
            rng=random.Random(int.from_bytes(hashlib.sha256(material).digest()[:8],'big'))
            attempts=0
            while evaluations<self.evaluations and attempts<self.evaluations*8:
                order=list(tasks);rng.shuffle(order);order=tuple(rng.choice(groups[t]) for t in order)
                evaluate(order);attempts+=1
            best=min(evaluated,key=lambda order:(evaluated[order][0],order))
        elif self.kind=='BEAM_INSERT':
            beam=[()]
            for _depth in range(min(len(tasks),4)):
                expansions=[]
                for prefix in beam:
                    done={str(candidates[i]['task_id']) for i in prefix}
                    remaining=[i for t in tasks if t not in done for i in groups[t]]
                    remaining.sort(key=lambda i:_rule_key(candidates[i],'CRITICAL',now))
                    for index in remaining[:max(4,self.beam_width*2)]:
                        order=complete(prefix+(index,));cost=evaluate(order)
                        expansions.append((cost,prefix+(index,),order))
                        if (cost,order)<(evaluated[best][0],best):best=order
                        if evaluations>=self.evaluations:break
                    if evaluations>=self.evaluations:break
                if not expansions:break
                beam=[prefix for _,prefix,_ in sorted(expansions)[:self.beam_width]]
                if evaluations>=self.evaluations:break
        if evaluated[best][0]>evaluated[baseline][0]:self.surrogate_violations+=1;raise AssertionError('Incumbent guarantee violated')
        self.search_evaluations+=evaluations;self.total_seconds+=time.perf_counter()-started
        self.last=dict(method=self.kind,baseline_cost=list(evaluated[baseline][0]),selected_cost=list(evaluated[best][0]),
            ready_tasks=len(taskset),all_ready_tasks=all_ready_tasks,candidate_count=len(candidates),complete_schedule_evaluations=evaluations,
            pair_translation_cache_entries=len(translation_cache),pair_translation_cache_hits=translation_hits,
            incumbent_first_task=candidates[baseline[0]]['task_id'],selected_first_task=candidates[best[0]]['task_id'],
            scope='Fixed ready-plan public surrogate; only selected first action is physically admitted by the execution engine.')
        return best[0]

    def __call__(self,candidates,context):return self.choose(candidates,context)

    @property
    def statistics(self):
        return dict(method=self.kind,calls=self.calls,search_evaluations=self.search_evaluations,
            surrogate_violations=self.surrogate_violations,total_policy_seconds=self.total_seconds,last=dict(self.last))

def make_policy(name='BEAM_INSERT',config=None):
    config=config or {}
    return SafeInsertionPolicy(name,evaluations=config.get('policy_evaluations',32),beam_width=config.get('policy_beam_width',4),
        max_ready_tasks=config.get('policy_max_ready_tasks',12),flow_weight=config.get('policy_flow_weight',.10),spatial_cell_m=config.get('policy_spatial_cell_m',20.))
