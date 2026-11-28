"""Deterministic full-body apron service research engine.

Stand aircraft are immobilized during this modelled service boundary. Vehicles
have explicit private parking, incoming travel, slow marshal-pad approach,
bounded service holding, retreat and return. All poses are numerical, with no
display-only offsets. Conservative swept polygons are reserved for each entire
primitive interval, including finite-duration rotation. The rotation model is
an admitted geometric prototype, not Ackermann wheel or tire dynamics.
"""
from __future__ import annotations
import copy,hashlib,heapq,json,math,time
try:
    import resource
except ImportError:  # Windows: read the native peak working-set equivalent.
    import ctypes
    from ctypes import wintypes
    class _MemoryCounters(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD),
                  ('PeakWorkingSetSize',ctypes.c_size_t),('WorkingSetSize',ctypes.c_size_t),
                  ('QuotaPeakPagedPoolUsage',ctypes.c_size_t),('QuotaPagedPoolUsage',ctypes.c_size_t),
                  ('QuotaPeakNonPagedPoolUsage',ctypes.c_size_t),('QuotaNonPagedPoolUsage',ctypes.c_size_t),
                  ('PagefileUsage',ctypes.c_size_t),('PeakPagefileUsage',ctypes.c_size_t)]
    def _peak_rss_mb():
        counters=_MemoryCounters();counters.cb=ctypes.sizeof(counters)
        get_process=ctypes.windll.kernel32.GetCurrentProcess
        get_process.restype=wintypes.HANDLE
        get_memory=ctypes.windll.psapi.GetProcessMemoryInfo
        get_memory.argtypes=[wintypes.HANDLE,ctypes.POINTER(_MemoryCounters),wintypes.DWORD]
        get_memory.restype=wintypes.BOOL
        if not get_memory(get_process(),ctypes.byref(counters),counters.cb):
            raise OSError('GetProcessMemoryInfo failed')
        return counters.PeakWorkingSetSize/(1024.0*1024.0)
else:
    def _peak_rss_mb():
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024.0
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from apron_sim.geometry import RoadNetwork
from apron_sim.scenario import make_scenario as base_scenario,TASK_SPECS,SPEEDS,keyed_rng
from safe_policies import make_policy
from .geometry import *
from .planner import BodyPlanner

ROOT=Path(__file__).resolve().parents[2]
CATEGORIES=['safety','bus','belt','fuel','catering','cleaning','water','tug']

def load(path):return json.loads(path.read_text(encoding='utf8'))
def expanded(poly,margin):return hull([(x+margin*math.cos(i*math.pi/4),z+margin*math.sin(i*math.pi/4)) for x,z in poly for i in range(8)])

def scenario(config):
    c=dict(config);c.setdefault('layout','zbtj_geo');c.setdefault('n_stands',8);c.setdefault('n_flights',6)
    c.setdefault('arrival_window_seconds',1200);c.setdefault('horizon_seconds',21600);c.setdefault('seed',1)
    c.setdefault('physical_fleet_per_category',2);c.setdefault('body_clearance_m',.75);c.setdefault('candidate_vehicle_limit',2)
    c.setdefault('stand_service_buffer_m',10.)
    c['strict_apron_surface']=True
    c.setdefault('operating_region','remote')
    c.setdefault('aircraft_types',['A320']);c.setdefault('motion_mode','whole_body_conservative_pivot')
    c['operational_rules']=dict(service_requires_secure=True,approach_speed_limit_mps=1.,final_approach_speed_mps=.2,brake_checks=2,brake_check_hold_seconds=2.,push_requires_other_equipment_clear=True,parking='Private non-overlapping staging disc; full route returning to initial pose; function inferred, not measured depot',aircraft_engines='Stationary service aircraft engines assumed off after secure prerequisite')
    if c['layout']!='zbtj_geo':raise ValueError('Whole-body model currently requires mapped zbtj_geo layout')
    source=load(ROOT/'configs/zbtj_operating_network.json');geo=load(ROOT/'web/geography/zbtj_scene.json')
    fallback=load(ROOT/'configs/a320_footprint.json')['projected_convex_hull_xz_m']
    catalogue=load(ROOT/'configs/aircraft_catalog.json') if (ROOT/'configs/aircraft_catalog.json').exists() else {'aircraft':[]}
    specs={x['id']:x for x in catalogue['aircraft']}
    if 'A320' not in specs:specs['A320']=dict(id='A320',length_m=37.6058,span_m=34.099,height_m=12.24455,footprint_local=fallback,passengers=150)
    elif specs['A320'].get('provenance_status')=='source_acquisition_in_progress':
        specs['A320']=dict(specs['A320'],length_m=37.6058,span_m=34.099,height_m=12.24455,footprint_local=fallback,footprint_source='Existing fixed M8 A320 source GLB transformed vertex convex hull')
    requested=list(c['aircraft_types'])
    if not requested or any(k not in specs for k in requested):raise ValueError('Unsupported aircraft_types; use catalogue ids')
    obstacles=[]
    for feature in geo['features']:
        if feature['closed'] and feature['kind'] in ('terminal','building','hangar','tower'):
            obstacles.append(dict(owner='building:'+feature['id'],kind='building',polygon=[tuple(p) for p in feature['points']]))
    static=SpatialIndex()
    for item in obstacles:static.add(item)
    selected=[];aircraft_by_stand={}
    # Largest selected aircraft is tested at every stand. The resulting static
    # footprint is a conservative union over types cycling through each stand.
    # This prevents an early route from using a future aircraft's parking body.
    types_by_slot={slot:set(requested[(j%len(requested))] for j in range(slot,max(c['n_flights'],c['n_stands']),c['n_stands'])) for slot in range(c['n_stands'])}
    for slot in range(c['n_stands']):
        chosen=None
        candidates=[s for s in source['stands'] if c['operating_region']!='remote' or str(s.get('ref','')).startswith('6')]
        for stand in candidates:
            if any(s['id']==stand['id'] for s in selected):continue
            pieces=[];poses={}
            for aircraft_type in sorted(types_by_slot[slot]):
                spec=specs[aircraft_type];yaw=stand['yaw'];length=spec['length_m']
                x=stand['nose_x_m']-math.sin(yaw)*length/2;z=stand['nose_z_m']-math.cos(yaw)*length/2
                local=spec.get('footprint_local') or rectangle(length,spec['span_m'])
                poly=transform(local,x,z,yaw);pieces+=poly;poses[aircraft_type]=dict(pose=dict(x=x,z=z,yaw=yaw),polygon=poly,spec=spec)
            union=hull(pieces)
            if static.blocked(expanded(union,c['stand_service_buffer_m'])):continue
            chosen=copy.deepcopy(stand);chosen['slot']=slot;chosen['aircraft_variants']=poses;selected.append(chosen)
            item=dict(owner='aircraft_envelope:'+stand['id'],kind='aircraft_envelope',polygon=union);obstacles.append(item);static.add(item)
            aircraft_by_stand[stand['id']]=chosen;break
        if chosen is None:raise ValueError(f'Only {len(selected)} whole-body compatible mapped stands for requested fleet; reduce stands/types or supply geometry')
    fleet={k:int(c.get('fleet',{}).get(k,c['physical_fleet_per_category'])) for k in CATEGORIES}
    if any(v<1 or v>40 for v in fleet.values()):raise ValueError('Whole-body category inventories must be1..40')
    source_config=dict(c,layout='linear',fleet=fleet,crew_counts=fleet,n_stands=len(selected))
    result=base_scenario(source_config);result['config'].update(c);mapping={f'ST{i:03d}':s['id'] for i,s in enumerate(selected)}
    model_manifest=load(ROOT/'web/assets/models/manifest.json')['models']
    aircraft=[]
    for i,f in enumerate(result['flights']):
        f['stand_id']=mapping[f['stand_id']];aircraft_type=requested[i%len(requested)];v=aircraft_by_stand[f['stand_id']]['aircraft_variants'][aircraft_type];sp=v['spec'];p=v['pose']
        f.update(aircraft_type=aircraft_type,aircraft_class=('wide' if sp['span_m']>40 else 'narrow'),passenger_count=sp.get('passengers',150),pose=p)
        aircraft.append(dict(id=f['id'],aircraft_type=aircraft_type,pose=p,dimensions=dict(length=sp['length_m'],width=sp['span_m'],height=sp['height_m']),footprint_local=sp.get('footprint_local') or rectangle(sp['length_m'],sp['span_m']),stand_id=f['stand_id']))
    flights={f['id']:f for f in result['flights']};task_specs={t[0]:t for t in TASK_SPECS}
    for t in result['tasks']:
        t['stand_id']=mapping[t['stand_id']];f=flights[t['flight_id']];workload=max(.4,f['passenger_count']/150)
        nominal=max(20,math.ceil(task_specs[t['task_type']][2]*workload*result['config']['service_duration_scale']))
        if t['task_type'] in ('board','deboard'):
            rate=result['config']['boarding_passengers_per_minute' if t['task_type']=='board' else 'deboarding_passengers_per_minute'];nominal=max(20,math.ceil(60*f['passenger_count']/rate*result['config']['service_duration_scale']))
        hidden_fraction=t['base_duration']/t['predicted_duration']
        work_cap=float(result['config'].get('work_clip_multiplier',result['config']['service_bound_multiplier']))
        bound=math.ceil(nominal*work_cap);actual=max(20,min(bound,math.ceil(nominal*hidden_fraction)))
        reservation_mult=float(result['config'].get('reservation_slack_multiplier',result['config']['service_bound_multiplier']))
        if result['config'].get('reservation_policy')=='nominal_bound':
            published=math.ceil(nominal*reservation_mult)
            if actual+t['repair_seconds']>published:
                raise ValueError('Realized work exceeds the policy-known nominal bound')
        else:
            published=max(actual+t['repair_seconds'],math.ceil(nominal*reservation_mult))
        t.update(predicted_duration=nominal,base_duration=actual,duration=actual+t['repair_seconds'],reservation_duration=published+(600 if result['config']['failure_rate'] else 0))
    bytask={t['id']:t for t in result['tasks']};children=defaultdict(list);cache={}
    for t in result['tasks']:
        for predecessor in t['predecessors']:children[predecessor].append(t['id'])
    def critical(tid):
        if tid not in cache:cache[tid]=bytask[tid]['predicted_duration']+max([critical(x) for x in children[tid]] or [0])
        return cache[tid]
    for t in result['tasks']:t['critical_remaining']=critical(t['id'])
    # Exogenous release key: flight release plus the nominal-duration longest
    # path to the task. Independent of dispatch decisions, realized durations
    # and event order; used only by the release-key FIFO replication.
    order=[];seen=set()
    def visit(tid):
        if tid in seen:return
        for p in bytask[tid]['predecessors']:visit(p)
        seen.add(tid);order.append(tid)
    for tid in bytask:visit(tid)
    exo={}
    for tid in order:
        t=bytask[tid];flight=flights[t['flight_id']]
        base=float(t['release'] if t['release']>flight['arrival'] else flight['arrival'])
        exo[tid]=max([exo[p]+float(bytask[p]['predicted_duration']) for p in t['predecessors']] or [base])
    for t in result['tasks']:
        t['exogenous_release_seconds']=exo[t['id']]
        t['release_seconds']=float(t['release'])
    for v in result['vehicles']:
        category=v['vehicle_type'];dims=model_manifest[category]['dimensions_m'] if category in model_manifest else dict(length=7.5,width=2.6,height=3.0)
        v['dimensions']=dict(dims);v['footprint_local']=rectangle(dims['length'],dims['width']);v['speed_mps']=min(v['speed_mps'],5.)
    data=copy.deepcopy(source['network']);data['stand_nodes']={s['id']:data['stand_nodes'][s['id']] for s in selected}
    result['network']=RoadNetwork(**data);result['aircraft']=aircraft;result['obstacles']=obstacles;result['navigation_areas']=[f['points'] for f in geo['features'] if f['kind']=='apron' and f['closed']]
    result['config'].update(layout='zbtj_geo',physical_mode='whole_body',geo_stands={s['id']:{**{k:v for k,v in s.items() if k!='aircraft_variants'},'aircraft_x':aircraft_by_stand[s['id']]['aircraft_variants'][sorted(s['aircraft_variants'])[0]]['pose']['x'],'aircraft_z':aircraft_by_stand[s['id']]['aircraft_variants'][sorted(s['aircraft_variants'])[0]]['pose']['z']} for s in selected},
        aircraft_motion_scope='Stationary stand-service boundary; no invented taxi/pushback animation. Departure is outside model boundary after equipment clears.',
        routing_scope='Mapped service roads and explicit inferred marshal-pad/dock/parking links; conservative full-body swept polygons, including parking and rotation.',
        vehicle_dynamics_scope='Geometric prototype with finite in-place rotation; not wheel-steering/tire dynamics; underwing access excluded by conservative projected aircraft envelope.',
        static_aircraft_scope='Reserve union of all assigned stand-body variants for entire episode; conservative even before arrival and after departure.')
    return result

class Simulator:
    def __init__(self,config,policy='PORTFOLIO',workers=1):
        self.scene=scenario(config);self.config=self.scene['config'];self.workers=max(1,int(workers));self.now=0;self.events=[];self.assignments=[];self.reservations=[];self.queue=[];self.counter=0
        self.policy=make_policy(policy,self.config) if isinstance(policy,str) else policy
        self.tasks={t['id']:t for t in self.scene['tasks']};self.flights={f['id']:f for f in self.scene['flights']};self.aircraft={a['id']:a for a in self.scene['aircraft']}
        self.vehicles={v['id']:v for v in self.scene['vehicles']};self.crews={c['id']:c for c in self.scene['crews']}
        self.task_state={k:dict(status='pending') for k in self.tasks};self.flight_state={k:dict(status='scheduled',on_block=None,departure=None) for k in self.flights}
        self.vehicle_free={k:0 for k in self.vehicles};self.crew_free={k:0 for k in self.crews};self.stand_owner={};self.waiting=defaultdict(list);self.ready_time={};self.zones=defaultdict(list)
        self.planner=BodyPlanner(self.scene['network'],self.scene['obstacles'],list(self.vehicles.values()),self.config,self.scene['navigation_areas'])
        self.trajectories={k:[dict(t=0,**v['initial_pose'],status='parked')] for k,v in self.vehicles.items()}
        self.latencies=[];self.decision_count=0;self.proposal_count=0;self.rejections=[];self.dispatch_ticks=set()
        self.peak_queue_length=len(self.queue)
        self.executor=ThreadPoolExecutor(max_workers=self.workers) if self.workers>1 else None
        for f in self.flights.values():self.schedule(f['arrival'],'arrival',f['id'])
        for v in self.vehicles.values():
            for outage in v.get('outage_windows',[]):self.schedule(outage['end'],'outage_recovery',v['id'])
        self.schedule(self.config['horizon_seconds'],'stop','system')
        self.initial_state=self.snapshot()
    def schedule(self,t,kind,identity):
        self.counter+=1;heapq.heappush(self.queue,(float(t),0 if kind=='service_complete' else 1 if kind=='returned' else 2,identity,self.counter,kind))
        self.peak_queue_length=max(self.peak_queue_length,len(self.queue))
    def request_dispatch(self,t):
        if t not in self.dispatch_ticks and t<=self.config['horizon_seconds']:
            self.dispatch_ticks.add(t);self.schedule(t,'dispatch','dispatch')
    def event(self,kind,payload):self.events.append(dict(time=self.now,type=kind,payload=copy.deepcopy(payload),id=f'E{len(self.events):07d}'))
    def snapshot(self):return dict(time=self.now,tasks=copy.deepcopy(self.task_state),flights=copy.deepcopy(self.flight_state),vehicles={k:dict(available_at=v) for k,v in self.vehicle_free.items()},crews={k:dict(available_at=v) for k,v in self.crew_free.items()},stand_owner=dict(self.stand_owner))
    def admitted(self,fid):
        f=self.flights[fid];sid=f['stand_id'];self.stand_owner[sid]=fid;self.flight_state[fid].update(status='on_stand',on_block=self.now);self.event('on_block',dict(flight_id=fid,stand_id=sid));self.request_dispatch(self.now)
    def ready(self,t):return self.flight_state[t['flight_id']]['status']=='on_stand' and self.task_state[t['id']]['status']=='pending' and all(self.task_state[p]['status']=='completed' for p in t['predecessors'])
    def candidate(self,args):
        t,v,crew=args;a=self.aircraft[t['flight_id']];route=self.planner.route(v,a,t['vehicle_type'])
        if route is None:return None
        template=self.planner.template(v,route,t['reservation_duration']);departure=self.planner.earliest(template,self.now,v['id'])
        # Published stand-zone intervals also hold until the complete trip is
        # clear. Actual durations do not enter candidate generation.
        for _ in range(30):
            service_start=departure+template['service_start'];finish=departure+template['duration'];changed=False
            for zone in t['zones']:
                for old in self.zones[(t['stand_id'],zone)]:
                    if service_start<old['end'] and finish>old['start']:
                        departure=math.ceil(old['end']-template['service_start']+.01);departure=self.planner.earliest(template,max(departure,self.now),v['id']);changed=True;break
                if changed:break
            if not changed:break
        service_start=departure+template['service_start'];finish=departure+template['duration']
        if service_start>self.config['horizon_seconds']:return None
        physical=[dict(start=departure+p['start'],end=departure+p['end'],polygon=p['polygon']) for p in template['primitives']]
        resources=[dict(resource_id=f"stand:{t['stand_id']}:{z}",start=service_start,end=finish) for z in t['zones']]
        return dict(id=t['id']+'|'+v['id'],task_id=t['id'],flight_id=t['flight_id'],stand_id=t['stand_id'],vehicle_id=v['id'],crew_id=crew['id'],dispatch_time=self.now,departure_time=departure,service_start=service_start,service_end=service_start+t['reservation_duration'],planned_service_end=service_start+t['reservation_duration'],completion_time=finish,nominal_duration=t['predicted_duration'],predicted_duration=t['predicted_duration'],critical_remaining=t['critical_remaining'],deadline=t['deadline'],ready_time=self.ready_time.setdefault(t['id'],self.now),released_at=float(t.get('exogenous_release_seconds',t.get('release',self.now))),distance_m=template['distance_m'],travel_seconds=template['service_start'],reservation_wait=departure-self.now,reservations=resources,physical_segments=physical,_template=template)
    def propose(self):
        requests=[]
        for t in sorted(self.tasks.values(),key=lambda t:t['id']):
            if not self.ready(t):continue
            category=t['vehicle_type'];crews=[c for c in self.crews.values() if c['crew_type']==category and self.crew_free[c['id']]<=self.now]
            if not crews:continue
            compatible=[v for v in self.vehicles.values() if v['vehicle_type']==category and self.vehicle_free[v['id']]<=self.now and not any(o['start']<=self.now<o['end'] for o in v.get('outage_windows',[]))]
            a=self.aircraft[t['flight_id']];compatible.sort(key=lambda v:(math.hypot(v['initial_pose']['x']-a['pose']['x'],v['initial_pose']['z']-a['pose']['z']),v['id']))
            for v in compatible[:self.config['candidate_vehicle_limit']]:requests.append((t,v,sorted(crews,key=lambda c:c['id'])[0]))
        if self.executor:answers=list(self.executor.map(self.candidate,requests))
        else:answers=[self.candidate(r) for r in requests]
        return [p for p in answers if p is not None]
    def commit(self,p):
        t=self.tasks[p['task_id']];aid=f'A{len(self.assignments):06d}';template=p.pop('_template');public={k:v for k,v in p.items() if k!='physical_segments'}
        actual_end=p['service_start']+t['duration'];a=dict(public,id=aid,service_end=actual_end,duration=t['duration'],reservation_duration=t['reservation_duration'],departure_time=p['departure_time'],source_node='parking:'+p['vehicle_id'],target_node='dock:'+t['id'],route_segments=[],road_reservations=[],stand_reservations=[],staging_reservations=[])
        self.planner.commit(template,p['departure_time'],p['vehicle_id'],aid)
        for resource in p['reservations']:
            zone=resource['resource_id'].rsplit(':',1)[-1];self.zones[(t['stand_id'],zone)].append(resource);self.reservations.append(dict(resource,assignment_id=aid))
        frames=self.trajectories[p['vehicle_id']];home=self.vehicles[p['vehicle_id']]['initial_pose']
        if frames[-1]['t']<p['departure_time']:frames.append(dict(t=p['departure_time'],**home,status='holding',assignment_id=aid))
        for primitive in template['primitives']:
            start=p['departure_time']+primitive['start'];end=p['departure_time']+primitive['end'];status=primitive['status']
            first=dict(t=start,x=primitive['a'][0],z=primitive['a'][1],yaw=primitive['yaw0'],status=status,assignment_id=aid)
            last=dict(t=end,x=primitive['b'][0],z=primitive['b'][1],yaw=primitive['yaw1'],status=status,assignment_id=aid)
            if frames and abs(frames[-1]['t']-start)<1e-8:frames[-1]=first
            else:frames.append(first)
            if status=='serving_or_reserved_hold' and actual_end<end:
                frames.append(dict(t=actual_end,x=primitive['a'][0],z=primitive['a'][1],yaw=primitive['yaw0'],status='reserved_dock_hold',assignment_id=aid))
            frames.append(last)
            if primitive['motion']=='linear':a['route_segments'].append(dict(start=start,end=end,x0=primitive['a'][0],y0=primitive['a'][1],x1=primitive['b'][0],y1=primitive['b'][1],status=status,yaw=primitive['yaw0']))
        frames[-1]['status']='parked';self.assignments.append(a);self.task_state[t['id']].update(status='assigned',assignment_id=aid)
        self.vehicle_free[p['vehicle_id']]=p['completion_time'];self.crew_free[p['crew_id']]=p['completion_time']
        self.event('dispatch',dict(assignment=a));self.schedule(actual_end,'service_complete',t['id']);self.schedule(p['completion_time'],'returned',aid)
    def run(self,cancel=None):
        started=time.perf_counter()
        try:
            while self.queue:
                when,_,identity,_,kind=heapq.heappop(self.queue);self.now=when
                if cancel and cancel():raise RuntimeError('Cancelled')
                if kind=='stop':break
                if kind=='arrival':
                    f=self.flights[identity]
                    if f['stand_id'] in self.stand_owner:self.waiting[f['stand_id']].append(identity);self.flight_state[identity]['status']='waiting'
                    else:self.admitted(identity)
                    self.event('arrival',dict(flight_id=identity))
                elif kind=='service_complete':
                    self.task_state[identity].update(status='completed',completion=self.now);self.event('service_complete',dict(task_id=identity,flight_id=self.tasks[identity]['flight_id']));self.request_dispatch(self.now)
                    if self.tasks[identity]['task_type']=='push':
                        fid=self.tasks[identity]['flight_id'];clear=max(a['completion_time'] for a in self.assignments if a['flight_id']==fid);self.schedule(max(clear,self.now),'departure',fid)
                elif kind=='returned':self.event('vehicle_parked',dict(assignment_id=identity));self.request_dispatch(self.now)
                elif kind=='outage_recovery':self.event('vehicle_recovered',dict(vehicle_id=identity));self.request_dispatch(self.now)
                elif kind=='departure':
                    f=self.flights[identity];self.flight_state[identity].update(status='departed',departure=self.now);self.stand_owner.pop(f['stand_id'],None);self.event('departure',dict(flight_id=identity))
                    if self.waiting[f['stand_id']]:self.admitted(self.waiting[f['stand_id']].pop(0))
                elif kind=='dispatch':
                    self.dispatch_ticks.discard(when)
                    while True:
                        tick=time.perf_counter();proposals=self.propose();self.proposal_count+=len(proposals)
                        if not proposals:break
                        context=dict(now=self.now,proposals=proposals,horizon_seconds=self.config['horizon_seconds'],
                            calendar_reservations=[r for intervals in self.zones.values() for r in intervals if r['end']>self.now],
                            physical_calendar=[r for r in self.planner.dynamic.items if r['end']>self.now])
                        if self.config.get('policy_physical_forecast',False):context['pairwise_translation']=self.planner.pair_translation
                        decision=self.policy.choose(proposals,context);self.commit(proposals[int(decision)]);self.decision_count+=1;self.latencies.append((time.perf_counter()-tick)*1000)
        finally:
            if self.executor:self.executor.shutdown(wait=True)
        horizon=self.config['horizon_seconds'];completed=[f for f in self.flights.values() if self.flight_state[f['id']]['status']=='departed']
        delay=sum(max(0.,(self.flight_state[f['id']]['departure'] if self.flight_state[f['id']]['departure'] is not None else horizon)-f['deadline'])/60 for f in self.flights.values())/max(1,len(self.flights))
        trajectories=[]
        for vid,v in self.vehicles.items():
            frames=self.trajectories[vid]
            if frames[-1]['t']<horizon:frames.append(dict(t=horizon,**v['initial_pose'],status='parked'))
            trajectories.append(dict(entity_id=vid,kind='vehicle',vehicle_type=v['vehicle_type'],dimensions=v['dimensions'],footprint_local=v['footprint_local'],keyframes=frames))
        for a in self.scene['aircraft']:
            fs=self.flight_state[a['id']];trajectories.append(dict(entity_id=a['id'],kind='aircraft',aircraft_type=a['aircraft_type'],dimensions=a['dimensions'],footprint_local=a['footprint_local'],active_from=fs['on_block'],active_until=fs['departure'] or horizon,keyframes=[dict(t=0,**a['pose'],status='stationary_stand')]))
        task_done=sum(t['status']=='completed' for t in self.task_state.values())
        result=dict(config=self.config,network=self.scene['network'].as_dict(),flights=list(self.flights.values()),tasks=list(self.tasks.values()),vehicles=list(self.vehicles.values()),crews=list(self.crews.values()),assignments=self.assignments,events=self.events,reservations=self.reservations,initial_state=self.initial_state,final_state=self.snapshot(),physical_trajectories=trajectories,
            physical_obstacles=[dict(id=o['owner'],kind=o['kind'],polygon=o['polygon']) for o in self.scene['obstacles']],runtime_seconds=time.perf_counter()-started,
            kpis=dict(K1_delay_min=delay,K2_turnaround_min=None,K6_violations_per_1000=None),diagnostics=dict(arrived_flights=sum(f['arrival']<=horizon for f in self.flights.values()),completed_flights=len(completed),censored_flights=len(self.flights)-len(completed),completion_rate=len(completed)/max(1,len(self.flights)),objective_delay_min=delay,task_completion_rate=task_done/max(1,len(self.tasks)),completed_tasks=task_done,decision_count=self.decision_count,candidate_proposals=self.proposal_count,committed_events=len(self.events),fleet_size=len(self.vehicles),crew_size=len(self.crews),throughput_flights_per_hour=len(completed)/(horizon/3600),static_route_rejections=self.planner.search_rejections),
            system=dict(source_scene='OSM ZBTJ and explicit whole-body approach/retreat research model',policy=getattr(self.policy,'name',str(self.policy)),physical_boundary=self.config['vehicle_dynamics_scope'],architecture='Read-only candidate geometry/timing proposals; deterministic ordered commitment; conservative swept-region reservations.'))
        result['physical_admission_audit']=dict(passed=True,scope='Every admitted swept region checked against static polygons and full-interval space-time reservations; independent exported-trajectory audit required.',accepted_primitives=len(self.planner.dynamic.items),rejected_static_routes=len(self.planner.search_rejections))
        result['diagnostics']['geometry_cache_hit']=self.planner.geometry_cache_hit
        result['diagnostics']['geometry_sha256']=self.planner.geometry_key
        result['diagnostics']['peak_queue_length']=self.peak_queue_length
        result['diagnostics']['peak_dynamic_intervals']=self.planner.dynamic.peak_items
        result['diagnostics']['final_dynamic_intervals']=len(self.planner.dynamic.items)
        # Process high-water mark at simulation end; subsequent independent
        # audits are excluded. Windows uses PeakWorkingSetSize, POSIX ru_maxrss.
        result['diagnostics']['process_peak_rss_mb']=_peak_rss_mb()
        result['diagnostics']['process_peak_rss_source']='resource.getrusage' if 'resource' in globals() else 'GetProcessMemoryInfo.PeakWorkingSetSize'
        result['diagnostics']['decision_latency_ms']=self.latencies
        if self.latencies:
            ordered=sorted(self.latencies);result['diagnostics']['decision_latency_p50_ms']=ordered[len(ordered)//2];result['diagnostics']['decision_latency_p95_ms']=ordered[min(len(ordered)-1,math.ceil(.95*len(ordered))-1)]
        result['policy_statistics']=getattr(self.policy,'statistics',getattr(self.policy,'last',{}))
        result['independent_audit']=dict(passed=None,scope='M8 moving-point auditor is inapplicable to new whole-body model; independent M9 export auditor must set result.')
        result['control_audit']=dict(passed=True,scope='Compute-and-replay only; no live controls accepted by this engine.')
        return result

def run(config,policy='PORTFOLIO',workers=1,**kwargs):
    if kwargs.get('publish') or kwargs.get('controls') or kwargs.get('live_speed',0):raise ValueError('M9 whole-body engine currently supports audited compute then replay; live mode is not emulated')
    return Simulator(config,policy,workers).run(kwargs.get('cancel'))
