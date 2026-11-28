"""Executable synthetic apron DES with deterministic parallel proposals.

Full means the detailed version of THIS prototype: network travel, finite
vehicles/crews, stand-zone exclusion and road/node reservations. It does not
mean a validated airport twin, low-level vehicle dynamics, or Time Warp.
"""
from __future__ import annotations

from collections import defaultdict
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import heapq
import json
import math
import time
import numpy as np

from apron_sim.geometry import edge_id, straight_path
from apron_sim.scenario import make_scenario, FUEL_IDLE_LPH, FUEL_MOVING_LPH

FEATURE_NAMES = ['constant', 'deadline_urgency', 'ready_wait', 'negative_travel',
                 'negative_service', 'flight_priority', 'flight_progress',
                 'critical_path', 'negative_slack', 'negative_reservation_wait',
                 'vehicle_category', 'stand_position']


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def state_hash(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _overlap(a, b):
    return a['start'] < b['end'] and b['start'] < a['end']


def edge_travel_seconds(length, speed, acceleration, braking):
    """Rest-to-rest timing; exported linear paths use equivalent mean speed."""
    if length <= 0:
        return 0
    ramp_distance=.5*speed*speed*(1/acceleration+1/braking)
    if length >= ramp_distance:
        seconds=speed/acceleration+speed/braking+(length-ramp_distance)/speed
    else:
        peak=math.sqrt(2*length/(1/acceleration+1/braking))
        seconds=peak/acceleration+peak/braking
    return max(1,math.ceil(seconds))


class IndexedIntervals(list):
    """Append-order ledger with conservative 120-second overlap buckets.

    Engine updates only shorten an existing stand endpoint. Its old bucket
    membership is therefore a safe superset; exact filtering uses the live dict.
    """
    bucket_seconds=120
    def __init__(self):
        super().__init__()
        self.buckets=defaultdict(list)
        self._prefix_size=-1
        self._sorted_starts=[]
        self._prefix_max=[]

    def append(self,item):
        index=len(self)
        super().append(item)
        for bucket in range(item['start']//self.bucket_seconds,
                            (item['end']-1)//self.bucket_seconds+1):
            self.buckets[bucket].append(index)

    def overlapping(self,start,end):
        if end<=start:
            return ()
        first=start//self.bucket_seconds
        last=(end-1)//self.bucket_seconds
        if first==last:
            indices=self.buckets.get(first,())
        else:
            indices=sorted({index for bucket in range(first,last+1)
                            for index in self.buckets.get(bucket,())})
        return [self[i] for i in indices if start<self[i]['end'] and self[i]['start']<end]

    def maximum_end_before(self,end,mutable=False):
        if mutable:
            # Only stand bookings can shrink. Their per-stand histories are
            # small, so scan live values rather than permit a stale maximum.
            return max((x['end'] for x in self if x['start']<end),default=-math.inf)
        if self._prefix_size!=len(self):
            ordered=sorted(self,key=lambda x:x['start'])
            self._sorted_starts=[x['start'] for x in ordered]
            highest=-math.inf
            prefix=[]
            for x in ordered:
                highest=max(highest,x['end'])
                prefix.append(highest)
            self._prefix_max=prefix
            self._prefix_size=len(self)
        index=bisect_left(self._sorted_starts,end)-1
        return self._prefix_max[index] if index>=0 else -math.inf

    def by_end_arrays(self,epoch,mutable=False):
        if getattr(self,'_end_size',-1)!=len(self) or (mutable and getattr(self,'_end_epoch',-1)!=epoch):
            ordered=sorted(self,key=lambda x:x['end'])
            self._end_starts=np.asarray([x['start'] for x in ordered],dtype=np.int64)
            self._end_ends=np.asarray([x['end'] for x in ordered],dtype=np.int64)
            self._end_size=len(self)
            self._end_epoch=epoch
        return self._end_starts,self._end_ends


class IndexedCalendars(defaultdict):
    def __init__(self):
        super().__init__(IndexedIntervals)
        self.epoch=0

    def overlapping(self,resource,start,end):
        items=self.get(resource)
        return items.overlapping(start,end) if items else ()

    def maximum_end_before(self,resource,end):
        items=self.get(resource)
        return items.maximum_end_before(end,mutable=resource.startswith('stand:')) if items else -math.inf

    def forbidden_translation(self,relative,departure):
        lows=[]
        highs=[]
        for rid,lo,hi in relative:
            items=self.get(rid)
            if not items:
                continue
            starts,ends=items.by_end_arrays(self.epoch,mutable=rid.startswith('stand:'))
            first=np.searchsorted(ends,departure+lo,side='right')
            if first<len(ends):
                lows.append(starts[first:]-hi)
                highs.append(ends[first:]-lo)
        if not lows:
            return np.empty(0,dtype=np.int64),np.empty(0,dtype=np.int64)
        lo=np.concatenate(lows)
        hi=np.concatenate(highs)
        order=np.argsort(lo,kind='stable')
        return lo[order],np.maximum.accumulate(hi[order])


def _route_template(network,path,vehicle,config):
    """Once-per-route immutable relative timings; same arithmetic as reference."""
    full=config['fidelity']=='full'
    speed=vehicle['speed_mps']*config['visibility_speed_factor']
    headway=int(config['road_headway_seconds'])
    edges=[]
    for a,b in zip(path,path[1:]):
        p,q=network.nodes[a],network.nodes[b]
        length=math.hypot(p['x']-q['x'],p['y']-q['y'])
        duration=(edge_travel_seconds(length,speed,config['acceleration_mps2'],config['braking_mps2'])
                  if full else max(1,math.ceil(length/speed)))
        edges.append((a,b,p,q,length,duration))
    minimum_mean_speed=min([x[4]/x[5] for x in edges if x[4]>0] or [speed])
    pad=math.ceil(2*config['node_clearance_m']/minimum_mean_speed)+headway
    segments,reservations=[],[]
    cursor=0
    for a,b,p,q,length,duration in edges:
        rid=edge_id(a,b)
        segments.append(dict(start=cursor,end=cursor+duration,x0=p['x'],y0=p['y'],
            x1=q['x'],y1=q['y'],distance_m=length,source_node=a,target_node=b,resource_id=rid))
        if full:
            reservations.extend([(rid,cursor,cursor+duration+headway),
                ('node:'+a,cursor-pad,cursor+pad),
                ('node:'+b,cursor+duration-pad,cursor+duration+pad)])
        cursor+=duration
    docking=int(config.get('docking_seconds',20)) if full else 1
    return segments,reservations,cursor+docking


def _travel_proposal(args):
    """Exact original shift recurrence with indexed, allocation-light queries."""
    task,vehicle,crew,now,network,calendars,config,path_data=args
    full=config['fidelity']=='full'
    path,distance,template=path_data
    relative_segments,relative_reservations,service_offset=template
    resources=[f"stand:{task['stand_id']}:{zone}" for zone in task['zones']]
    overlap_query=calendars.overlapping
    maximum_query=calendars.maximum_end_before
    shielded=full and config['shield']
    compiled=None
    translation_relative=relative_reservations+[(rid,service_offset,service_offset+task['reservation_duration']) for rid in resources]
    shift=0
    detected=False
    attempts=0
    while True:
        departure=now+shift
        service_start=max(now+1,departure+service_offset)
        end=service_start+task['reservation_duration']
        conflict_count=0
        delta=0
        if shielded:
            if attempts>=3 and service_offset>=1:
                if compiled is None:
                    compiled=calendars.forbidden_translation(translation_relative,departure)
                lo,hi=compiled
                index=np.searchsorted(lo,departure,side='left')-1
                if index>=0 and hi[index]>departure:
                    conflict_count=1
                    delta=int(hi[index])-departure+1
            else:
                for rid,lo,hi in relative_reservations:
                    start=departure+lo
                    highest=maximum_query(rid,departure+hi)
                    if highest>start:
                        conflict_count=1
                        delta=max(delta,highest-start+1)
                for rid in resources:
                    highest=maximum_query(rid,end)
                    if highest>service_start:
                        conflict_count=1
                        delta=max(delta,highest-service_start+1)
        else:
            # Unshielded negative controls retain exact overlap counts.
            for rid,lo,hi in relative_reservations:
                start=departure+lo
                for booked in overlap_query(rid,start,departure+hi):
                    conflict_count+=1
                    delta=max(delta,booked['end']-start+1)
            for rid in resources:
                for booked in overlap_query(rid,service_start,end):
                    conflict_count+=1
                    delta=max(delta,booked['end']-service_start+1)
        if conflict_count:
            detected=True
        if not conflict_count or not (full and config['shield']):
            staging=[]
            if full and departure>now:
                slots=int(config.get('depot_staging_slots',100000)) if vehicle['node']=='depot' else config['staging_slots_per_origin']
                for slot in range(slots):
                    rid=f"staging:{vehicle['node']}:{slot}"
                    if not overlap_query(rid,now,departure):
                        staging=[dict(resource_id=rid,start=now,end=departure)]
                        break
                if not staging:
                    return None
            segments=[{**segment,'start':departure+segment['start'],'end':departure+segment['end']}
                      for segment in relative_segments]
            reservations=[dict(resource_id=rid,start=departure+lo,end=departure+hi)
                          for rid,lo,hi in relative_reservations]
            stand=[dict(resource_id=rid,start=service_start,end=end) for rid in resources]
            return dict(task_id=task['id'],vehicle_id=vehicle['id'],crew_id=crew['id'],
                departure=departure,service_start=service_start,service_end=end,
                route_segments=segments,road_reservations=reservations,staging_reservations=staging,
                source_node=vehicle['node'],target_node=path[-1],stand_reservations=stand,distance_m=distance,
                reservation_wait=shift,potential_conflict=detected,
                initial_overlap_count=conflict_count,search_iterations=attempts)
        shift+=max(1,math.ceil(delta))
        attempts+=1
        if attempts>20000:
            raise RuntimeError('Reservation search did not converge; no unsafe fallback is admitted')


class Simulator:
    def __init__(self, config, policy, workers, trace):
        self.scenario = make_scenario(config)
        self.config = self.scenario['config']
        self.network = self.scenario['network']
        self.policy = policy or 'fcfs'
        self.workers, self.trace = int(workers), bool(trace)
        if self.workers < 1:
            raise ValueError('workers must be positive')
        self.executor = ThreadPoolExecutor(max_workers=self.workers) if self.workers>1 else None
        self.tasks = {t['id']:copy.deepcopy(t) for t in self.scenario['tasks']}
        self.flights = {f['id']:copy.deepcopy(f) for f in self.scenario['flights']}
        self.vehicles = {v['id']:{**v,'busy_until':0,'assignment_id':None} for v in self.scenario['vehicles']}
        self.config.setdefault('depot_staging_slots',len(self.vehicles))
        self.crews = {c['id']:{**c,'busy_until':0,'assignment_id':None} for c in self.scenario['crews']}
        self.task_state = {tid:{'status':'pending'} for tid in self.tasks}
        self.flight_state = {fid:{'status':'scheduled','on_block':None,'departure':None} for fid in self.flights}
        self.tasks_by_flight = {fid:sorted(tid for tid,t in self.tasks.items() if t['flight_id']==fid) for fid in self.flights}
        self.stand_owner = {}
        self.waiting = defaultdict(list)
        self.calendars = IndexedCalendars()
        self.reservations, self.assignments, self.events = [], [], []
        self.queue, self.counters, self.dispatch_pending = [], defaultdict(int), {}
        self.now = 0
        self.decisions = self.proposals = self.potential_conflicts = self.interventions = 0
        self.resolved_within120 = 0
        self.latencies = []
        self.history = hashlib.sha256()
        self.paths = {}
        self.route_templates = {}
        self.scenario_digest = state_hash({k:v if k!='network' else v.as_dict()
                                          for k,v in self.scenario.items()})
        for flight in self.flights.values():
            self.schedule(flight['arrival'],2,flight['id'],'arrival',{'flight_id':flight['id']})
        for vehicle in self.vehicles.values():
            vehicle['outage_until']=0
            for window in vehicle.get('outage_windows',[]):
                self.schedule(window['start'],1,vehicle['id'],'vehicle_outage_start',{'vehicle_id':vehicle['id'],'until':window['end']})
                self.schedule(window['end'],1,vehicle['id'],'vehicle_outage_end',{'vehicle_id':vehicle['id']})
        self.schedule(self.config['horizon_seconds'],10**9,'system.stop','stop',{})
        self.initial_state = copy.deepcopy(self.snapshot())

    def schedule(self, when, priority, origin, kind, payload):
        if int(when)!=when or when<0:
            raise ValueError('Event times are nonnegative integer seconds')
        count=self.counters[origin]
        self.counters[origin]+=1
        identity=f'{origin}#{count}'
        heapq.heappush(self.queue,(int(when),priority,origin,identity,kind,payload,count))

    def request_dispatch(self, now, phase=4):
        if now<=self.config['horizon_seconds'] and now not in self.dispatch_pending:
            self.dispatch_pending[now]=phase
            self.schedule(now,phase,'system.dispatch','dispatch',{})

    def snapshot(self):
        # Ended reservation history is immutable and no longer influences any
        # future transition. Its entire content is committed by the ledger hash.
        active={key:[x for x in value if x['end']>self.now]
                for key,value in sorted(self.calendars.items())}
        active={key:value for key,value in active.items() if value}
        return dict(time=self.now,scenario_sha256=self.scenario_digest,
                    tasks=self.task_state,flights=self.flight_state,
                    vehicles=self.vehicles,crews=self.crews,
                    stand_owner=self.stand_owner,
                    waiting={k:list(v) for k,v in sorted(self.waiting.items()) if v},
                    active_reservations=active,
                    pending_events=[list(e) for e in sorted(self.queue)],
                    event_origin_counters=dict(sorted(self.counters.items())),
                    dispatch_pending=dict(sorted(self.dispatch_pending.items())),
                    assignment_history_sha256=self.history.hexdigest(),
                    cumulative=dict(decisions=self.decisions,potential_conflicts=self.potential_conflicts,
                                    interventions=self.interventions,resolved_within120=self.resolved_within120))

    def admit(self,fid):
        flight=self.flights[fid]
        self.stand_owner[flight['stand_id']]=fid
        self.flight_state[fid].update(status='on_stand',on_block=self.now)
        self.request_dispatch(self.now)

    def candidates(self):
        self.calendars.epoch+=1
        ready=[]
        for tid,task in self.tasks.items():
            if self.task_state[tid]['status']!='pending':
                continue
            if self.flight_state[task['flight_id']]['status']!='on_stand' or task['release']>self.now:
                continue
            if not all(self.task_state[p]['status']=='completed' for p in task['predecessors']):
                continue
            ready.append(task)
        args=[]
        for task in sorted(ready,key=lambda t:t['id']):
            crews=[c for c in self.crews.values() if c['crew_type']==task['vehicle_type'] and c['assignment_id'] is None]
            if not crews:
                continue
            crew=min(crews,key=lambda c:c['id'])
            target=self.network.stand_nodes[task['stand_id']]
            available=[]
            for v in self.vehicles.values():
                if v['vehicle_type']!=task['vehicle_type'] or v['assignment_id'] is not None or v['outage_until']>self.now:
                    continue
                key=(v['node'],target,self.config['fidelity'])
                if key not in self.paths:
                    self.paths[key]=(self.network.shortest_path(v['node'],target)
                                     if self.config['fidelity']=='full' else straight_path(self.network,v['node'],target))
                template_key=(key,v['speed_mps'])
                if template_key not in self.route_templates:
                    self.route_templates[template_key]=_route_template(self.network,self.paths[key][0],v,self.config)
                path_data=(*self.paths[key],self.route_templates[template_key])
                available.append((self.paths[key][1],v['id'],v,path_data))
            limit=int(self.config['candidate_vehicle_limit'])
            for _,_,v,path in sorted(available)[:limit]:
                args.append((task,v,crew,self.now,self.network,self.calendars,self.config,path))
        proposals=list(self.executor.map(_travel_proposal,args)) if self.executor else [_travel_proposal(a) for a in args]
        self.proposals+=len(proposals)
        return [p for p in proposals if p is not None]

    def features(self,proposals):
        categories=sorted({v['vehicle_type'] for v in self.vehicles.values()})
        rows=[]
        for p in proposals:
            t=self.tasks[p['task_id']];f=self.flights[t['flight_id']]
            done=sum(self.task_state[x]['status']=='completed' for x in self.tasks_by_flight[f['id']])
            ready=max([t['release'],self.flight_state[f['id']]['on_block']]+[self.task_state[x]['service_end'] for x in t['predecessors']])
            slack=t['deadline']-self.now-t['critical_remaining']
            row=[1.,(self.now-t['deadline'])/3600.,(self.now-ready)/3600.,
                 -p['distance_m']/1500.,-t['predicted_duration']/1800.,f['priority'],
                 done/max(1,len(self.tasks_by_flight[f['id']])),t['critical_remaining']/3600.,
                 -slack/3600.,-p['reservation_wait']/1800.,
                 categories.index(t['vehicle_type'])/max(1,len(categories)-1),
                 list(sorted(self.network.stand_nodes)).index(t['stand_id'])/max(1,len(self.network.stand_nodes)-1)]
            rows.append(row)
        return np.clip(np.asarray(rows,dtype=np.float64),-10,10)

    def choose(self,proposals):
        features=self.features(proposals)
        observable=[]
        for p in proposals:
            t=self.tasks[p['task_id']];f=self.flights[t['flight_id']]
            ready=max([t['release'],self.flight_state[f['id']]['on_block']]+[self.task_state[x]['service_end'] for x in t['predecessors']])
            observable.append(dict(task_id=t['id'],flight_id=f['id'],vehicle_id=p['vehicle_id'],crew_id=p['crew_id'],
                dispatch_time=self.now,stand_id=t['stand_id'],vehicle_type=t['vehicle_type'],service_start=p['service_start'],
                service_end=p['service_end'],departure=p['departure'],route_segments=copy.deepcopy(p['route_segments']),
                road_reservations=copy.deepcopy(p['road_reservations']),stand_reservations=copy.deepcopy(p['stand_reservations']),
                staging_reservations=copy.deepcopy(p['staging_reservations']),predicted_duration=t['predicted_duration'],
                critical_remaining=t['critical_remaining'],deadline=t['deadline'],
                on_block=self.flight_state[f['id']]['on_block'],ready_time=ready,
                reservation_wait=p['reservation_wait'],distance_m=p['distance_m'],priority=f['priority']))
        context=dict(time=self.now,remaining_flights=sum(f['status']!='departed' for f in self.flight_state.values()),
                     completed_flights=sum(f['status']=='departed' for f in self.flight_state.values()),
                     candidate_task_ids=[p['task_id'] for p in proposals],
                     candidate_vehicle_ids=[p['vehicle_id'] for p in proposals],feature_names=FEATURE_NAMES,
                     proposals=observable,candidate_flight_ids=[p['flight_id'] for p in observable],
                     remaining_nominal_critical=[p['critical_remaining'] for p in observable],
                     deadlines=[p['deadline'] for p in observable],flight_priority=[p['priority'] for p in observable])
        if callable(self.policy):
            scores=np.asarray(self.policy(features,context),dtype=float)
        elif isinstance(self.policy,dict):
            if self.policy.get('kind')!='linear':
                raise ValueError('Supported descriptor kind: linear')
            weights=np.asarray(self.policy['weights'],dtype=float)
            if weights.shape!=(len(FEATURE_NAMES),):
                raise ValueError('Linear policy requires twelve weights')
            scores=features@weights
        elif self.policy=='edd':
            scores=features[:,1]+features[:,8]+.2*features[:,3]
        elif self.policy=='fcfs':
            # FCFS uses immutable release order; deterministic lexical ties.
            scores=np.asarray([-self.tasks[p['task_id']]['release'] for p in proposals],float)
        else:
            raise ValueError('Unknown policy')
        if scores.shape!=(len(proposals),) or not np.isfinite(scores).all():
            raise ValueError('Policy must return one finite score per candidate')
        if self.config['ruleset']=='aircraft_priority':
            scores=scores+1000*features[:,5]
        return int(np.argmax(scores))

    def commit_assignment(self,p):
        task=self.tasks[p['task_id']]
        aid=f"AS:{task['id']}"
        vehicle=self.vehicles[p['vehicle_id']]
        crew=self.crews[p['crew_id']]
        actual_end=p['service_start']+task['duration']
        actual_stand=[{**x,'end':actual_end} for x in p['stand_reservations']]
        a=dict(id=aid,task_id=task['id'],flight_id=task['flight_id'],stand_id=task['stand_id'],
               vehicle_id=vehicle['id'],crew_id=crew['id'],vehicle_type=task['vehicle_type'],
               dispatch_time=self.now,departure_time=p['departure'],service_start=p['service_start'],
               service_end=actual_end,completion_time=actual_end,planned_service_end=p['service_end'],
               duration=task['duration'],route_segments=p['route_segments'],
               predicted_duration=task['predicted_duration'],reservation_duration=task['reservation_duration'],
               stand_reservations=actual_stand,staging_reservations=p['staging_reservations'],
               source_node=p['source_node'],target_node=p['target_node'],distance_m=p['distance_m'],
               reservation_wait=p['reservation_wait'],potential_conflict=p['potential_conflict'])
        self.assignments.append(a)
        self.history.update(canonical(a)+b'\n')
        for interval in p['road_reservations']+p['stand_reservations']+p['staging_reservations']:
            booked={**interval,'assignment_id':aid,'vehicle_id':vehicle['id']}
            self.calendars[interval['resource_id']].append(booked)
            self.reservations.append({**booked,'end':actual_end} if interval['resource_id'].startswith('stand:') else dict(booked))
        self.task_state[task['id']].update(status='assigned',assignment_id=aid)
        vehicle.update(busy_until=p['service_end'],assignment_id=aid)
        crew.update(busy_until=p['service_end'],assignment_id=aid)
        self.decisions+=1
        if p['potential_conflict']:
            self.potential_conflicts+=1
            if p['reservation_wait']>0:
                self.interventions+=1
            if p['reservation_wait']<=120 and self.config['shield']:
                self.resolved_within120+=1
        self.schedule(p['service_start'],3,task['id'],'service_start',{'task_id':task['id'],'assignment_id':aid})
        self.schedule(actual_end,0,task['id'],'service_end',{'task_id':task['id'],'assignment_id':aid})
        if p['departure']>self.now:
            self.schedule(p['departure'],2,task['id'],'route_departure',{'assignment_id':aid})
        return a

    def run(self):
        while self.queue:
            when,priority,entity,event_id,kind,payload,counter=heapq.heappop(self.queue)
            self.now=when
            payload=copy.deepcopy(payload)
            if kind=='arrival':
                fid=payload['flight_id'];stand=self.flights[fid]['stand_id']
                self.flight_state[fid]['status']='waiting_stand'
                if stand not in self.stand_owner:
                    self.admit(fid)
                else:
                    self.waiting[stand].append(fid)
            elif kind=='dispatch':
                self.dispatch_pending.pop(when,None)
                started=time.perf_counter()
                proposals=self.candidates()
                if proposals:
                    chosen=proposals[self.choose(proposals)]
                    payload['assignment']=self.commit_assignment(chosen)
                    self.request_dispatch(when,priority+1)
                self.latencies.append((time.perf_counter()-started)*1000.)
            elif kind=='service_start':
                tid=payload['task_id']
                self.task_state[tid].update(status='running',service_start=when)
            elif kind=='service_end':
                tid=payload['task_id'];task=self.tasks[tid]
                self.task_state[tid].update(status='completed',service_end=when)
                assignment=next(a for a in reversed(self.assignments) if a['task_id']==tid)
                for zone in task['zones']:
                    for booked in self.calendars[f"stand:{task['stand_id']}:{zone}"]:
                        if booked['assignment_id']==assignment['id']:
                            booked['end']=when
                self.vehicles[assignment['vehicle_id']].update(assignment_id=None,node=self.network.stand_nodes[task['stand_id']])
                self.crews[assignment['crew_id']]['assignment_id']=None
                fid=task['flight_id']
                if all(self.task_state[x]['status']=='completed' for x in self.tasks_by_flight[fid]):
                    self.schedule(when,1,fid,'departure',{'flight_id':fid})
                self.request_dispatch(when)
            elif kind=='vehicle_outage_start':
                self.vehicles[payload['vehicle_id']]['outage_until']=payload['until']
                self.request_dispatch(when)
            elif kind=='vehicle_outage_end':
                self.vehicles[payload['vehicle_id']]['outage_until']=0
                self.request_dispatch(when)
            elif kind=='route_departure':
                self.request_dispatch(when)
            elif kind=='departure':
                fid=payload['flight_id'];stand=self.flights[fid]['stand_id']
                self.flight_state[fid].update(status='departed',departure=when)
                del self.stand_owner[stand]
                if self.waiting[stand]:
                    nextfid=min(self.waiting[stand],key=lambda f:(self.flights[f]['arrival'],f))
                    self.waiting[stand].remove(nextfid)
                    self.admit(nextfid)
            elif kind!='stop':
                raise ValueError('Unknown event '+kind)
            if self.trace:
                record=dict(time=when,type=kind,time_tick=when,priority=priority,
                                        entity_id=entity,event_id=event_id,origin_entity_id=entity,
                                        origin_event_counter=counter,event_type=kind,payload=payload)
                if self.config.get('hash_each_event',True):
                    record['post_state_sha256']=state_hash(self.snapshot())
                self.events.append(record)
            if kind=='stop':
                break
        final=copy.deepcopy(self.snapshot())
        return self.summarize(final)

    def summarize(self,final):
        horizon=self.config['horizon_seconds']
        arrived=[fid for fid,f in self.flights.items() if f['arrival']<=horizon]
        completed=[fid for fid in arrived if self.flight_state[fid]['status']=='departed']
        censored=[fid for fid in arrived if fid not in completed]
        delays=[max(0,self.flight_state[fid]['departure']-self.flights[fid]['deadline'])/60 for fid in completed]
        turn=[(self.flight_state[fid]['departure']-self.flight_state[fid]['on_block'])/60 for fid in completed]
        restricted=[max(0,(self.flight_state[fid]['departure'] if fid in completed else horizon)-self.flights[fid]['deadline'])/60 for fid in arrived]
        movements=len(arrived)+len(completed)
        # Count unique assignment pairs with observed overlapping reservation
        # intervals. This is a model event proxy, not a physical accident rate.
        unsafe=set()
        for intervals in self.calendars.values():
            active=[]
            for item in sorted(intervals,key=lambda x:(x['start'],x['end'],x['assignment_id'])):
                if item['start']>=horizon:
                    continue
                active=[x for x in active if x['end']>item['start']]
                for other in active:
                    if item['assignment_id']!=other['assignment_id'] and _overlap(item,other):
                        unsafe.add(tuple(sorted((item['assignment_id'],other['assignment_id']))))
                active.append(item)
        busy=sum(max(0,min(horizon,a['completion_time'])-a['dispatch_time']) for a in self.assignments)
        distance=travel_seconds=fuel=wait=0.
        for a in self.assignments:
            actual_move=0.
            for seg in a['route_segments']:
                dt=max(0,min(horizon,seg['end'])-seg['start'])
                distance+=seg['distance_m']*dt/(seg['end']-seg['start'])
                actual_move+=dt
            travel_seconds+=actual_move
            actual_busy=max(0,min(horizon,a['completion_time'])-a['dispatch_time'])
            fuel+=actual_move/3600*FUEL_MOVING_LPH[a['vehicle_type']]
            fuel+=max(0,actual_busy-actual_move)/3600*FUEL_IDLE_LPH[a['vehicle_type']]
            wait+=max(0,min(horizon,a['service_start'])-a['dispatch_time'])
        byairline=defaultdict(list)
        for fid,d in zip(completed,delays):
            byairline[self.flights[fid]['airline']].append(d)
        am=np.asarray([np.mean(v) for v in byairline.values()])
        gini=float(np.abs(am[:,None]-am[None,:]).sum()/(2*len(am)**2*am.mean())) if len(am) and am.mean()>0 else 0.
        average=lambda values:float(np.mean(values)) if values else None
        k=dict(K1_delay_min=average(delays),K2_turnaround_min=average(turn),
               K3_docking_min=(self.config.get('docking_seconds',20) if self.config['fidelity']=='full' else 1)/60,
               K4_resolution_pct=100*self.resolved_within120/self.potential_conflicts if self.potential_conflicts else None,
               K5_conflicts_per_1000=1000*self.potential_conflicts/max(1,movements),
               K6_violations_per_1000=1000*len(unsafe)/max(1,movements),
               K7_utilisation_pct=100*busy/max(1,len(self.vehicles)*horizon),
               K8_empty_ratio_pct=100. if distance else 0.,K9_fuel_l_per_movement=fuel/max(1,movements),
               K10_latency_p50_ms=float(np.quantile(self.latencies,.5)) if self.latencies else None,
               K10_latency_p95_ms=float(np.quantile(self.latencies,.95)) if self.latencies else None,
               K11_episodes_to_target=None,K12_delay_gini=gini)
        d=dict(arrived_flights=len(arrived),completed_flights=len(completed),censored_flights=len(censored),
               not_arrived_flights=len(self.flights)-len(arrived),movements=movements,
               completion_rate=len(completed)/max(1,len(arrived)),
               objective_delay_min=average(restricted) if restricted else 0.,
               task_completion_rate=sum(t['status']=='completed' for t in self.task_state.values())/max(1,len(self.tasks)),
               mean_task_wait_min=wait/max(1,len(self.assignments))/60,
               unsafe_overlap_pairs=len(unsafe),potential_conflicts=self.potential_conflicts,
               shield_interventions=self.interventions,decision_count=self.decisions,
               candidate_proposals=self.proposals,committed_events=len(self.events),
               total_distance_m=distance,travel_seconds=travel_seconds,fuel_l=fuel,
               fleet_size=len(self.vehicles),crew_size=len(self.crews),
               failure_tasks=sum(t['failure'] for t in self.tasks.values()),
               failure_semantics='optional hidden task-duration extensions plus nonpreemptive persistent vehicle outage windows',
               vehicle_outage_windows=sum(len(v.get('outage_windows',[])) for v in self.vehicles.values()),
               staging_scope='finite dispatch holding slots per origin; idle equipment parking is outside model',
               k8_scope='all modeled trips are unloaded repositioning; loaded trips omitted',
               k4_scope='selected proposal conflict delayed <=120s; not original observed PET episode KPI',
               k6_scope='unique assignment pairs with overlapping observed road/node/stand reservations; geometric oracle reported independently')
        return dict(config=self.config,kpis=k,diagnostics=d,assignments=self.assignments,
                    events=self.events,initial_state=self.initial_state,final_state=final,
                    tasks=list(self.tasks.values()),flights=list(self.flights.values()),
                    vehicles=self.scenario['vehicles'],crews=self.scenario['crews'],
                    reservations=self.reservations,network=self.network.as_dict(),
                    model=dict(minimum_separation_m=self.config['node_clearance_m'],
                               mobile_categories=sorted({v['vehicle_type'] for v in self.vehicles.values()}),
                               scope='synthetic mesoscopic stochastic turnaround; not airport-validated',
                               forecast_information='nominal service and critical paths; published bounds; realized durations hidden until completion',
                               architecture='synchronous parallel candidate proposals, ordered commit; no rollback'),
                    tick_quantum_ns=1_000_000_000,rng_algorithm='sha256-keyed-PCG64-task-draw-v1')


def run_simulation(config:dict,policy=None,*,workers=1,trace=False)->dict:
    start=time.perf_counter()
    engine=Simulator(config,policy,workers,trace)
    try:
        result=engine.run()
    finally:
        if engine.executor:
            engine.executor.shutdown(wait=True)
    result['runtime_seconds']=time.perf_counter()-start
    return result
