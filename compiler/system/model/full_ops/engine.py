"""Complete moving-aircraft cycles with explicit finite local equipment pods.

This is an auditable research operation model, not an approved airport manual.
Aircraft/GSE ports and inventory are declared assumptions unless source-tagged.
"""
from __future__ import annotations
from pathlib import Path
import copy,json,math,time,hashlib,heapq
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from body_audit import Polygon
from shapely.geometry import LineString
from .layout import build_layout,aircraft_routes
from .motion import build_motion,make_towing_relation,coupled_tug_frames,derive_tug_pose,world_point,angle_delta,MotionPlanningError
from .assets import aircraft_spec,aircraft_ports,source_metadata
from .reservations import BodyCalendar,StaticWorld,intervals,pose_shape,rectangle,ReservationError

ROOT=Path(__file__).resolve().parents[2]
CATS=['safety','bus','belt','fuel','catering','cleaning','water','tug','stairs']
TASKS=[('secure','safety',90,[]),('deboard','bus',450,['secure']),('unload','belt',300,['secure']),
    ('fuel','fuel',480,['deboard']),('cater','catering',300,['deboard']),('clean','cleaning',420,['deboard']),
    ('water','water',180,['secure']),('load','belt',360,['unload']),
    ('board','bus',750,['fuel','cater','clean','load','water']),('inspect','safety',120,['board'])]

def move_local(p,x,z):
    q=world_point(dict(p,y=0.),[x,0.,z]);return q[0],q[2]
def copy_frames(frames,shift=0.,status=None,assignment=None):
    return [dict(p,t=float(p['t'])+shift,**({'status':status} if status else {}),**({'assignment_id':assignment} if assignment else {})) for p in frames]
def concat(*groups):
    answer=[]
    for group in groups:
        for p in group:
            p=dict(p)
            if answer and abs(answer[-1]['t']-p['t'])<1e-7:
                if math.hypot(answer[-1]['x']-p['x'],answer[-1]['z']-p['z'])>1e-4 or abs(angle_delta(answer[-1]['yaw'],p['yaw']))>1e-4:raise ReservationError('Phase pose discontinuity')
                answer[-1]=p
            else:answer.append(p)
    return answer
def hold(p,start,end,status):return [dict(p,t=float(start),status=status,speed_mps=0.),dict(p,t=float(end),status=status,speed_mps=0.)]
def motion(points,start,speed,radius,yaw=None,reverse=False,status='taxi',wheelbase=12.):
    return build_motion(points,start,speed,radius,yaw,reverse,wheelbase_m=wheelbase,status=status,sample_step_m=3.)

class ResourceCalendar:
    def __init__(self):self.book=defaultdict(list)
    def earliest(self,key,start,duration):
        value=float(start)
        for a,b in sorted(self.book[key]):
            if value+duration<=a:break
            if value<b and value+duration>a:value=b
        return value
    def add(self,key,start,end):self.book[key].append((start,end))

class Simulator:
    def __init__(self,config,policy='FULL_FCFS',workers=1):
        if policy not in ('FULL_FCFS','SAFE_FIFO'):
            raise ValueError('Full-cycle model supports FULL_FCFS / SAFE_FIFO only')
        self.config=dict(config);c=self.config
        c.setdefault('capacity_mode','capacity_lab');c.setdefault('n_stands',16);c['stand_count']=c['n_stands']
        c.setdefault('n_flights',c['n_stands']);c.setdefault('initial_parked',max(0,c['n_stands']//2))
        c.setdefault('horizon_seconds',43200);c.setdefault('aircraft_types',['A319','A320','A321','E195'])
        c.setdefault('arrival_mode','taxi_in');c.setdefault('seed',20261029);c.setdefault('service_duration_scale',1.)
        c.setdefault('aircraft_min_turn_radius_m',15. if c['capacity_mode']=='mapped' else 25.);c.setdefault('visibility_speed_factor',1.)
        c.setdefault('crew_per_category',max(1,math.ceil(c['n_stands']/4)))
        c.setdefault('vehicle_outage_probability',.08);c.setdefault('body_clearance_m',.75)
        c.update(physical_model='full_ops',layout='zbtj_geo',model_version='M10-moving-aircraft-1',
            equipment_allocation='Nine finite local GSE units per stand with shared category crews; engineering inventory, not measured airport stock',
            ports='Actual source-triangle contacts with inferred operational role, not OEM-approved fittings',
            controls='Recompute audited full cycle and replay; no actual airport live feed')
        source_types=sorted(set(c['aircraft_types']));self.workers=max(1,min(4,int(workers)))
        if self.workers>1:
            with ThreadPoolExecutor(max_workers=self.workers) as executor:list(executor.map(aircraft_ports,source_types))
        else:
            for type_id in source_types:aircraft_ports(type_id)
        self.layout=build_layout(c);self.stands=self.layout['stands'];self.actors={};self.trajectories={};self.flights=[]
        for index,stand in enumerate(self.stands):
            spec=aircraft_spec(c['aircraft_types'][index%len(c['aircraft_types'])]);stand['design_center_x']=stand['x'];stand['design_center_z']=stand['z']
            stand['x']=stand['nose_x_m']-math.sin(stand['yaw'])*spec['length_m']/2
            stand['z']=stand['nose_z_m']-math.cos(stand['yaw'])*spec['length_m']/2
            stand['stop_reference_aircraft_type']=spec['id']
        if self.layout['capacity_mode']=='capacity_lab':
            self.layout['display_surfaces']=copy.deepcopy(self.layout['display_surfaces'])
            bounds=self.layout['bounds'];ground=[[bounds[0]-500,bounds[1]-500],[bounds[2]+500,bounds[1]-500],[bounds[2]+500,bounds[3]+500],[bounds[0]-500,bounds[3]+500]]
            self.layout['display_surfaces'].insert(0,dict(id='LAB_GROUND',kind='ground',closed=True,points=ground,elevation_m=-.08))
            for r in self.layout['runways']:self.layout['display_surfaces'].append(dict(id=r['id'],kind='runway',closed=False,points=r['points'],width_m=r['width_m']))
            for b in self.layout['buildings']:self.layout['display_surfaces'].append(dict(id=b['id'],kind=b['kind'],closed=True,points=b['polygon'],height_m=b.get('height_m',15.)))
            # Explicitly design and display the laboratory's runway links;
            # these surfaces are never inserted into the mapped Tianjin case.
            for i,stand in enumerate(self.stands):
                routes=aircraft_routes(self.layout,stand,i%2)
                for key in ['taxi_in','taxi_out','lineup']:
                    poly=LineString(routes[key]).buffer(15.,join_style=1)
                    feature=dict(id=f'LAB_ROUTE_{i}_{key}',kind='taxiway',closed=True,polygon=[list(p) for p in poly.exterior.coords],points=[list(p) for p in poly.exterior.coords],width=30.)
                    self.layout['surfaces'].append(feature);self.layout['display_surfaces'].append(feature)
        self.tasks=[];self.assignments=[];self.events=[];self.phases=[];self.connections=[];self.relations=[];self.states={};self.rejections=[]
        self.book=ResourceCalendar();self.calendar=BodyCalendar(clearance=c['body_clearance_m']);self.crews=defaultdict(lambda:[0.]*c['crew_per_category'])
        self.stand_free=defaultdict(float);self.actor_free=defaultdict(float);self.completed={};self.routes={}
        self.models=json.loads((ROOT/'web/assets/models/manifest.json').read_text(encoding='utf8'))['models']
        self.aircraft=[]
        for slot,s in enumerate(self.stands):
            kind=c['aircraft_types'][slot%len(c['aircraft_types'])];spec=aircraft_spec(kind)
            p=dict(x=s['x'],z=s['z'],yaw=s['yaw'],y=0.)
            actor=dict(id='stand_aircraft:'+s['id'],kind='aircraft',aircraft_type=kind,stand_id=s['id'],pose=p,
                dimensions=dict(length=spec['length_m'],width=spec['span_m'],height=spec['height_m']),footprint_local=spec['footprint_local'])
            actor['_shape']=Polygon(spec['footprint_local']);actor['_radius']=max(math.hypot(*p) for p in spec['footprint_local'])
            self.aircraft.append(actor)
        self.world=StaticWorld(self.layout,self.aircraft,clearance=c['body_clearance_m'])
        for stand,plane in zip(self.stands,self.aircraft):self.make_equipment(stand,plane)

    def emit(self,t,kind,**payload):self.events.append(dict(time=float(t),type=kind,payload=payload))
    def available(self,actor,time_value):
        value=float(time_value)
        for start,end in actor.get('outage_windows',[]):
            if start<=value<end:value=end
        return value
    def phase(self,fid,name,start,end):self.phases.append(dict(flight_id=fid,phase=name,start=float(start),end=float(end)))
    def add_frames(self,actor,frames,assignment=None):
        old=self.trajectories[actor['id']]
        if frames[0]['t']<old[-1]['t']-1e-6:raise ReservationError('Reused equipment time reversal')
        if frames[0]['t']>old[-1]['t']+1e-6:old.append(dict(old[-1],t=frames[0]['t'],status='parked'))
        self.trajectories[actor['id']]=concat(old,copy_frames(frames,assignment=assignment))

    def make_equipment(self,stand,plane):
        p=plane['pose'];ports=aircraft_ports(plane['aircraft_type']);self.routes[stand['id']]={}
        selected=[]
        roles={'safety':'nose_gear','bus':'door_left','stairs':'door_left','belt':'cargo_right','fuel':'fuel_right','catering':'catering_right','cleaning':'door_left','water':'water_right'}
        for index,category in enumerate(CATS):
            dims=dict(self.models.get(category,{}).get('dimensions_m',dict(length=7.5,width=2.6,height=3.)))
            actor=dict(id='V_'+stand['id']+'_'+category,kind='vehicle',vehicle_type=category,stand_id=stand['id'],dimensions=dims,
                footprint_local=[[-dims['width']/2,-dims['length']/2],[dims['width']/2,-dims['length']/2],[dims['width']/2,dims['length']/2],[-dims['width']/2,dims['length']/2]])
            actor['_shape']=rectangle(dims['length'],dims['width']);actor['_radius']=math.hypot(dims['length']/2,dims['width']/2)
            if category=='tug':
                dummy=hold(plane['pose'],0,1,'pushback')
                dummy[-1]['x']-=math.sin(p['yaw'])*.01;dummy[-1]['z']-=math.cos(p['yaw'])*.01
                for frame in dummy:frame.update(signed_speed_mps=-1.,speed_mps=1.)
                relation=make_towing_relation(plane['id'],actor['id'],dummy,plane['dimensions'],dims,nose_gear_local=[ports['nose_gear'][k] for k in ['x','y','z']])
                dock=derive_tug_pose(plane['pose'],relation,0);yaw=dock['yaw'];home=dict(x=dock['x']+math.sin(yaw)*14,z=dock['z']+math.cos(yaw)*14,y=0.,yaw=yaw)
                path=motion([[home['x'],home['z']],[dock['x'],dock['z']]],0,.8,4,yaw,True,status='tug_approach',wheelbase=3.)
                ok,reason=self.world.clear(actor,path,stand['id'])
                if not ok:raise ReservationError('Tug home/approach infeasible at '+stand['id']+':'+str(reason))
                actor['initial_pose']=home;actor['dock_pose']={k:dock[k] for k in ['x','y','z','yaw']};route=dict(outbound=path,home=home,dock=actor['dock_pose'],relation_template=relation)
            else:
                role=roles[category];port=ports[role];side=-1 if category in ['bus','stairs','cleaning','safety'] else 1
                # Rear-facing approach keeps body heading fixed; gear changes
                # happen only while stationary, without an in-place pivot.
                dock=None;reason='no candidate'
                offsets={'bus':[-17,-23,-29],'stairs':[0.,3.,-3.],'cleaning':[12.,18.,24.],'safety':[-25.,-32.,-39.]}.get(category,[0.,6.,-6.,12.,-12.])
                for zoffset in offsets:
                    for gap in [.8,2.,4.,7.]:
                        lx=port['x']+side*(dims['length']/2+gap);lz=port['z']+zoffset;yaw=p['yaw']+side*math.pi/2
                        x,z=move_local(p,lx,lz);candidate=dict(x=x,z=z,y=0.,yaw=yaw)
                        for travel in [14.,20.,26.]:
                            if abs(lx)+travel-dims['length']/2<plane['dimensions']['width']/2+1.:continue
                            home=dict(x=x+math.sin(yaw)*travel,z=z+math.cos(yaw)*travel,y=0.,yaw=yaw)
                            path=motion([[home['x'],home['z']],[x,z]],0,.8,4,yaw,True,status='docking_reverse',wheelbase=3.)
                            ok,reason=self.world.clear(actor,path,stand['id'])
                            if not ok:continue
                            body=pose_shape(actor['_shape'],candidate)
                            if any(body.intersection(old).area>1e-7 for old in selected):reason='simultaneous_dock_body_conflict';continue
                            dock=candidate;break
                        if dock:break
                    if dock:break
                if dock is None:raise ReservationError('GSE '+category+' infeasible at '+stand['id']+':'+str(reason))
                actor['initial_pose']=home;actor['dock_pose']=dock
                actor['aircraft_port']=[float(port[k]) for k in ['x','y','z']]
                actor['vehicle_port']=[0.,min(port['y'],dims['height']),-dims['length']/2]
                route=dict(outbound=path,home=home,dock=dock)
                selected.append(pose_shape(actor['_shape'],dock))
            self.actors[actor['id']]=actor;self.trajectories[actor['id']]=[dict(actor['initial_pose'],t=0.,status='parked')]
            generator=np.random.default_rng(int.from_bytes(hashlib.sha256(f"{self.config['seed']}|{actor['id']}|outage".encode()).digest()[:8],'big'))
            probability=min(1.,self.config['vehicle_outage_probability']*(4 if self.config.get('stress')=='disruption' else 1))
            actor['outage_windows']=[]
            if generator.random()<probability:
                outstart=float(generator.uniform(0,self.config['horizon_seconds']*.8));outend=outstart+float(generator.integers(600,1801));actor['outage_windows']=[(outstart,outend)]
                self.emit(outstart,'equipment_unavailable',vehicle_id=actor['id']);self.emit(outend,'equipment_recovered',vehicle_id=actor['id'])
            self.world.park(actor,actor['initial_pose']);self.routes[stand['id']][category]=route

    def trip(self,fid,stand,category,ready,duration,task_id,kind=None):
        actor=self.actors['V_'+stand['id']+'_'+category];route=self.routes[stand['id']][category]
        incoming=copy_frames(route['outbound']);arrival=incoming[-1]['t'];dock=route['dock'];home=route['home']
        # Two explicit stationary checks followed by actual service. Their
        # durations are engineering settings, not an asserted standard clause.
        checks=hold(dock,arrival,arrival+4,'brake_checks');service_start=arrival+4
        serving=hold(dock,service_start,service_start+duration,'serving_or_reserved_hold')
        returning=motion([[dock['x'],dock['z']],[home['x'],home['z']]],service_start+duration,.8,4,dock['yaw'],False,status='retreat_and_return',wheelbase=3.)
        frames=concat(incoming,checks,serving,returning)
        crew=self.crews[category];ci=min(range(len(crew)),key=lambda i:crew[i]);requested=max(ready,self.actor_free[actor['id']],crew[ci])
        parts=intervals(actor,frames);shift=self.available(actor,requested)
        for _ in range(10):
            admitted=self.calendar.earliest(parts,shift);available=self.available(actor,admitted)
            if available==admitted:shift=admitted;break
            shift=available
        self.calendar.commit(parts,shift);frames=copy_frames(frames,shift);start=service_start+shift;end=start+duration
        aid='A'+str(len(self.assignments)).zfill(6);self.add_frames(actor,frames,aid);crew[ci]=frames[-1]['t'];self.actor_free[actor['id']]=frames[-1]['t']
        record=dict(id=aid,task_id=task_id,flight_id=fid,stand_id=stand['id'],vehicle_id=actor['id'],crew_id=f'C_{category}_{ci}',dispatch_time=shift,
            departure_time=shift,service_start=start,service_end=end,planned_service_end=end,completion_time=frames[-1]['t'],source_node=stand['id']+'_pod',target_node=stand['id'],route_segments=[])
        for a,b in zip(frames,frames[1:]):
            if math.hypot(a['x']-b['x'],a['z']-b['z'])>1e-6:record['route_segments'].append(dict(start=a['t'],end=b['t'],x0=a['x'],y0=a['z'],x1=b['x'],y1=b['z'],status=a['status']))
        self.assignments.append(record);self.emit(shift,'dispatch',assignment=record);self.emit(start,'equipment_connected',flight_id=fid,vehicle_id=actor['id'],task_id=task_id);self.emit(end,'equipment_disconnected',flight_id=fid,vehicle_id=actor['id'],task_id=task_id)
        if category not in ['safety','bus']:
            self.connections.append(dict(id='CON_'+aid,flight_id=fid,vehicle_id=actor['id'],start=start,end=end,kind=kind or {'fuel':'hose','belt':'belt','catering':'platform','water':'hose','cleaning':'access_route','stairs':'stairs'}.get(category,'cable'),
                aircraft_anchor_local=actor['aircraft_port'],vehicle_anchor_local=actor['vehicle_port'],port_provenance='source triangle; inferred operational role, not OEM fitting'))
        return record

    def deploy_stairs(self,fid,stand,ready):
        actor=self.actors['V_'+stand['id']+'_stairs'];route=self.routes[stand['id']]['stairs'];frames=copy_frames(route['outbound'])
        arrival=frames[-1]['t'];frames=concat(frames,hold(route['dock'],arrival,arrival+4,'stairs_deploy'))
        parts=intervals(actor,frames);shift=self.available(actor,max(ready,self.actor_free[actor['id']]))
        for _ in range(10):
            admitted=self.calendar.earliest(parts,shift);available=self.available(actor,admitted)
            if admitted==available:shift=admitted;break
            shift=available
        self.calendar.commit(parts,shift);frames=copy_frames(frames,shift);self.add_frames(actor,frames,fid+':stairs')
        atdock=frames[-1]['t'];before=len(self.calendar.items)
        self.calendar.commit(intervals(actor,hold(route['dock'],atdock,max(atdock+1,self.config['horizon_seconds']*20),'stairs_connected')))
        held=list(range(before,len(self.calendar.items)));aid=fid+':stairs';tid=fid+':stairs_deploy'
        record=dict(id=aid,task_id=tid,flight_id=fid,stand_id=stand['id'],vehicle_id=actor['id'],crew_id='stairs_team_'+stand['id'],
            dispatch_time=shift,service_start=atdock-4,service_end=atdock,planned_service_end=atdock,completion_time=None,route_segments=[])
        self.assignments.append(record);self.tasks.append(dict(id=tid,flight_id=fid,stand_id=stand['id'],task_type='stairs_deploy',vehicle_type='stairs',predecessors=[fid+':secure'],zones=[],predicted_duration=4.))
        self.emit(atdock,'equipment_connected',flight_id=fid,vehicle_id=actor['id'],task_id=tid)
        return dict(record=record,held=held,atdock=atdock,actor=actor,route=route)

    def finish_stairs(self,fid,case,end):
        actor,route=case['actor'],case['route'];dock,home=route['dock'],route['home'];ready=end+5
        returning=motion([[dock['x'],dock['z']],[home['x'],home['z']]],0,.8,4,dock['yaw'],False,status='stairs_retreat',wheelbase=3.)
        parts=intervals(actor,returning);shift=self.calendar.earliest(parts,ready)
        for index in case['held']:self.calendar.items[index]['end']=shift
        self.calendar.commit(parts,shift);frames=concat(hold(dock,case['atdock'],shift,'stairs_connected'),copy_frames(returning,shift))
        self.add_frames(actor,frames,fid+':stairs');self.actor_free[actor['id']]=frames[-1]['t'];case['record']['completion_time']=frames[-1]['t']
        self.connections.append(dict(id='STAIRS_'+fid,flight_id=fid,vehicle_id=actor['id'],start=case['atdock'],end=shift,kind='stairs',aircraft_anchor_local=actor['aircraft_port'],vehicle_anchor_local=actor['vehicle_port'],port_provenance='inferred source-surface contact'))
        self.emit(shift,'equipment_disconnected',flight_id=fid,vehicle_id=actor['id'],task_id=fid+':stairs_deploy')
        return frames[-1]['t']

    def arrival(self,fid,stand,plane,route,planned):
        c=self.config;radius=c['aircraft_min_turn_radius_m'];rwy=route['runway'];path=copy.deepcopy(route['taxi_in'])
        # Align the roll-to-exit transition with the runway reference axis;
        # the short connection to the public taxi node remains inferred.
        runway_forward=(math.sin(rwy['yaw']),math.cos(rwy['yaw']))
        projection=(path[0][0]-rwy['start'][0])*runway_forward[0]+(path[0][1]-rwy['start'][1])*runway_forward[1]
        path=[[rwy['start'][0]+runway_forward[0]*(projection-distance),rwy['start'][1]+runway_forward[1]*(projection-distance)] for distance in [180.,90.]]+path
        towing=c['arrival_mode']=='tow_in';u=(math.sin(plane['pose']['yaw']),math.cos(plane['pose']['yaw']))
        if towing:
            transfer=[plane['pose']['x']-u[0]*60,plane['pose']['z']-u[1]*60]
            if math.dist(path[-2],path[-1])<65:raise ReservationError('Tow-in needs a clear straight60m transfer lead-in')
            path[-1]=transfer
        taxi=build_motion(path,0,5.*c['visibility_speed_factor'],radius,status='taxi_in',sample_step_m=3.,start_speed_mps=4.)
        start=taxi[0];touch=rwy['start'];yaw=rwy['yaw'];direction=(math.sin(yaw),math.cos(yaw))
        if abs(angle_delta(yaw,start['yaw']))>.02:raise ReservationError('Landing-roll and taxi-exit headings disagree')
        roll_distance=math.dist(touch,[start['x'],start['z']]);speed0=55.;speed1=taxi[0]['speed_mps'];brake=(speed0**2-speed1**2)/(2*roll_distance)
        if not .15<=brake<=2.5:raise ReservationError('Landing distance cannot support declared ground deceleration')
        approach_distance=1500.;approach_time=approach_distance/speed0;approach=[]
        for fraction in np.linspace(0,1,61):
            remaining=approach_distance*(1-fraction)
            approach.append(dict(t=float(fraction*approach_time),x=touch[0]-direction[0]*remaining,z=touch[1]-direction[1]*remaining,y=remaining*.0524,yaw=yaw,speed_mps=speed0,status='approach'))
        roll=[]
        for distance in np.linspace(0,roll_distance,max(3,math.ceil(roll_distance/8))):
            speed=math.sqrt(max(speed1**2,speed0**2-2*brake*float(distance)));elapsed=(speed0-speed)/brake
            roll.append(dict(t=approach_time+elapsed,x=touch[0]+direction[0]*float(distance),z=touch[1]+direction[1]*float(distance),y=0.,yaw=yaw,speed_mps=speed,status='landing_roll'))
        taxi=copy_frames(taxi,roll[-1]['t']);airframes=concat(approach,roll,taxi);extra=[];relation=None;clear_delta=0.
        if towing:
            tug=self.actors['V_'+stand['id']+'_tug'];pod=self.routes[stand['id']]['tug'];ports=aircraft_ports(plane['aircraft_type'])
            transferpose=taxi[-1];towstart=taxi[-1]['t']+250.
            tow=motion([[transferpose['x'],transferpose['z']],[plane['pose']['x'],plane['pose']['z']]],towstart,1.2,radius,plane['pose']['yaw'],False,status='tow_in')
            detach=tow[-1]['t']+20
            relation=make_towing_relation(fid,tug['id'],tow,plane['dimensions'],tug['dimensions'],start=towstart-20,end=detach,phase='tow_in',nose_gear_local=[ports['nose_gear'][k] for k in ['x','y','z']])
            target=derive_tug_pose(transferpose,relation,towstart);home=pod['home']
            incoming=motion([[home['x'],home['z']],[target['x'],target['z']]],taxi[-1]['t']+5,.8,4.,home['yaw'],True,status='tug_transfer_approach',wheelbase=3.)
            actual_towstart=incoming[-1]['t']+20;adjust=actual_towstart-towstart;tow=copy_frames(tow,adjust);detach+=adjust
            relation['start']+=adjust;relation['end']+=adjust
            for row in relation['articulation_keyframes']:row['t']+=adjust
            coupled=coupled_tug_frames(tow,relation);return_start=detach
            returning=motion([[coupled[-1]['x'],coupled[-1]['z']],[home['x'],home['z']]],return_start,.8,4.,home['yaw'],False,status='tug_return',wheelbase=3.)
            tugframes=concat(incoming,hold(target,incoming[-1]['t'],actual_towstart,'tow_attach'),coupled,hold(coupled[-1],tow[-1]['t'],detach,'tow_detach'),returning)
            tug['_ignore_parent']=True;ok,reason=self.world.clear(tug,tugframes,stand['id']);tug.pop('_ignore_parent',None)
            if not ok:raise ReservationError('Tow-in tractor path invalid:'+str(reason))
            airframes=concat(airframes,hold(transferpose,taxi[-1]['t'],actual_towstart,'tow_attach'),tow)
            extra=intervals(tug,tugframes);clear_delta=returning[-1]['t']-tow[-1]['t']
        ok,reason=self.world.clear(plane,airframes,stand['id'])
        if not ok:raise ReservationError(fid+' arrival static check:'+str(reason))
        parts=intervals(plane,airframes)+extra;requested=max(planned,self.stand_free[stand['id']]);shift=requested
        if relation:shift=max(shift,self.actor_free[tug['id']]-incoming[0]['t'])
        # Reserve the active runway until the entire aircraft has cleared it.
        runway_shape=LineString(rwy['points']).buffer(rwy['width_m']/2+5.)
        clear_time=taxi[-1]['t']
        for frame in taxi:
            if not pose_shape(plane['_shape'],frame).intersects(runway_shape):clear_time=frame['t'];break
        for _ in range(100):
            admitted=self.calendar.earliest(parts,shift)
            runway_slot=self.book.earliest(route['runway_id'],admitted,clear_time+30.)
            if relation:runway_slot+=self.available(tug,runway_slot+incoming[0]['t'])-(runway_slot+incoming[0]['t'])
            if abs(runway_slot-shift)<1e-7:shift=runway_slot;break
            shift=runway_slot
        else:raise ReservationError('Arrival runway/body admission failed')
        self.calendar.commit(parts,shift);self.book.add(route['runway_id'],shift,shift+clear_time+30.)
        if relation:
            tugframes=copy_frames(tugframes,shift);self.add_frames(tug,tugframes,fid+':tow_in');self.actor_free[tug['id']]=tugframes[-1]['t']
            relation['start']+=shift;relation['end']+=shift
            for row in relation['articulation_keyframes']:row['t']+=shift
            self.relations.append(relation)
            for event,t in [('engines_shutdown_for_tow',taxi[-1]['t']),('parking_brake_set',taxi[-1]['t']),('steering_bypass_installed',actual_towstart-15),('cockpit_tow_confirmed',actual_towstart-5),('parking_brake_released',actual_towstart),('towbar_disconnected',detach-5),('steering_bypass_removed',detach)]:self.emit(t+shift,event,flight_id=fid,vehicle_id=tug['id'])
            self.phase(fid,'tow_in',tow[0]['t']+shift,tow[-1]['t']+shift)
        self.phase(fid,'approach',shift,approach_time+shift);self.phase(fid,'landing_roll',approach_time+shift,roll[-1]['t']+shift);self.phase(fid,'taxi_in',taxi[0]['t']+shift,taxi[-1]['t']+shift)
        self.emit(shift,'landing_clearance',flight_id=fid,runway_id=route['runway_id']);self.emit(clear_time+shift,'runway_vacated',flight_id=fid,runway_id=route['runway_id'])
        airframes=copy_frames(airframes,shift)
        return airframes,airframes[-1]['t'],airframes[0]['t'],airframes[-1]['t']+clear_delta

    def flight(self,index):
        c=self.config;slot=index%len(self.stands);stand=self.stands[slot];plane=copy.copy(self.aircraft[slot]);fid=f'F{index:04d}';plane['id']=fid
        spec=aircraft_spec(plane['aircraft_type']);self.actors[fid]=plane;radius=float(c['aircraft_min_turn_radius_m']);runway_index=index%2
        if c['capacity_mode']=='mapped':
            errors=[]
            for choice in [0,1]:
                try:
                    candidate=aircraft_routes(self.layout,stand,choice)
                    previous=None
                    for phase in ['taxi_in','pushback','taxi_out','lineup']:
                        trial=motion(candidate[phase],0,3.,radius,reverse=phase=='pushback')
                        if phase in ['taxi_out','lineup'] and abs(angle_delta(previous,trial[0]['yaw']))>.02:raise ReservationError('Mapped phase tangent mismatch')
                        previous=trial[-1]['yaw']
                    route=candidate;break
                except (ValueError,MotionPlanningError) as exc:errors.append(str(exc))
            else:raise ReservationError('No continuous mapped aircraft cycle:'+str(errors))
        else:route=aircraft_routes(self.layout,stand,runway_index)
        self.routes[fid]=route
        initial=index<min(c['initial_parked'],len(self.stands));planned=(index-min(c['initial_parked'],len(self.stands)))*float(c.get('arrival_interval_seconds',105.)) if not initial else 0.
        rwy=route['runway'];factor=c['visibility_speed_factor'];airframes=[];stand_ready=0.
        if initial:
            on=max(0.,self.stand_free[stand['id']]);airframes=[dict(plane['pose'],t=on,status='on_block')];active=on
        else:
            airframes,on,active,stand_ready=self.arrival(fid,stand,plane,route,planned)
        self.emit(on,'on_block',flight_id=fid,stand_id=stand['id']);self.emit(on+2,'engines_shutdown',flight_id=fid);self.emit(on+5,'parking_brake_set',flight_id=fid);self.emit(on+8,'wheel_chocks_set',flight_id=fid)
        ends={};returns=[];stairs=None
        for name,category,base,pre in TASKS:
            tid=fid+':'+name;ready=max([on+10,stand_ready]+[ends[p] for p in pre]);duration=base*c['service_duration_scale']
            # Keyed variability is fixed before scheduling and explicitly known
            # to this offline deterministic planning study.
            key=int.from_bytes(hashlib.sha256(f"{c['seed']}|{fid}|{name}".encode()).digest()[:8],'big');rng=np.random.default_rng(key)
            duration=max(20.,float(math.ceil(duration*float(rng.lognormal(-.02,.20)))))
            if name=='deboard':
                stairs=self.deploy_stairs(fid,stand,ready);ready=max(ready,stairs['atdock'])
            record=self.trip(fid,stand,category,ready,duration,tid)
            if category=='bus' and stairs:
                bus=self.actors[record['vehicle_id']];step=stairs['actor']
                self.connections.append(dict(id='PAX_'+record['id'],flight_id=fid,vehicle_id=bus['id'],target_vehicle_id=step['id'],start=record['service_start'],end=record['service_end'],kind='passenger_route',vehicle_anchor_local=[0.,.2,-bus['dimensions']['length']/2],target_anchor_local=[0.,.2,step['dimensions']['length']/2]))
            ends[name]=record['service_end'];returns.append(record['completion_time']);self.tasks.append(dict(id=tid,flight_id=fid,stand_id=stand['id'],task_type=name,vehicle_type=category,predecessors=[fid+':'+p for p in pre],zones=[],predicted_duration=duration))
            self.emit(record['service_end'],'service_complete',flight_id=fid,task_id=tid)
        if stairs:returns.append(self.finish_stairs(fid,stairs,ends['board']))
        ready=max(returns+[on])+20.;self.phase(fid,'servicing',on+10,ready)
        depart,tug_record,relation=self.departure(fid,stand,plane,route,ready)
        airframes=concat(airframes,hold(plane['pose'],on,depart[0]['t'],'on_stand'),depart)
        self.trajectories[fid]=airframes;self.relations.append(relation);self.stand_free[stand['id']]=next(p['t'] for p in depart if p['status']=='pushback')
        departure=depart[-1]['t'];self.emit(departure,'departure',flight_id=fid);self.states[fid]=dict(on_block=on,departure=departure,status='departed')
        self.flights.append(dict(id=fid,stand_id=stand['id'],aircraft_type=plane['aircraft_type'],pose=plane['pose'],arrival=active,planned_arrival=planned,deadline=planned+3600,passenger_count=spec['passengers'],initial_parked=initial))
        self.tasks.append(dict(id=fid+':push',flight_id=fid,stand_id=stand['id'],task_type='push',vehicle_type='tug',predecessors=[fid+':inspect'],zones=[],predicted_duration=depart[-1]['t']-depart[0]['t']))

    def departure(self,fid,stand,plane,route,ready):
        c=self.config;actor=self.actors['V_'+stand['id']+'_tug'];pod=self.routes[stand['id']]['tug'];radius=c['aircraft_min_turn_radius_m']
        approach=copy_frames(pod['outbound']);attach=approach[-1]['t']+20
        push=motion(route['pushback'],attach,1.3,radius,plane['pose']['yaw'],True,status='pushback')
        endpush=push[-1]['t'];release=push[-1];holdend=endpush+25
        taxi=motion(route['taxi_out'],holdend,5.*c['visibility_speed_factor'],radius,release['yaw'],False,status='taxi_out')
        holdpose=taxi[-1];holdstart=taxi[-1]['t'];runway=route['runway'];lineup=motion(route['lineup'],holdstart+30,3.,radius,holdpose['yaw'],False,status='lineup')
        endpoint=lineup[-1];u=(math.sin(endpoint['yaw']),math.cos(endpoint['yaw']));length=max(600.,min(1800.,runway['length_m']-400))
        # Ground roll and climb are explicit research boundary kinematics.
        takeoff=[];take_start=endpoint['t'];acc=1.5;rotate=65.;run=rotate*rotate/(2*acc);rolltime=rotate/acc
        for dt in np.arange(0,rolltime+20.1,1.):
            v=min(rotate,acc*dt);distance=.5*acc*dt*dt if dt<=rolltime else run+rotate*(dt-rolltime)
            takeoff.append(dict(t=take_start+float(dt),x=endpoint['x']+u[0]*distance,z=endpoint['z']+u[1]*distance,y=max(0.,dt-rolltime)*4.,yaw=endpoint['yaw'],speed_mps=v,status='takeoff_roll' if dt<=rolltime else 'airborne'))
        flightframes=concat(hold(plane['pose'],0,attach,'tug_attach'),push,hold(release,endpush,holdend,'tug_detach'),taxi,hold(holdpose,holdstart,holdstart+30,'hold_short'),lineup,takeoff)
        ports=aircraft_ports(plane['aircraft_type']);relation=make_towing_relation(fid,actor['id'],push,plane['dimensions'],actor['dimensions'],start=approach[-1]['t'],end=holdend,phase='pushback',nose_gear_local=[ports['nose_gear'][k] for k in ['x','y','z']])
        coupled=coupled_tug_frames(push,relation);last=coupled[-1];home=pod['home'];returning=None;return_errors=[]
        for distance in [65.,85.,105.,-65.,-85.]:
            x,z=move_local(plane['pose'],distance,0.)
            points=[[last['x'],last['z']],[x,last['z']],[x,home['z']-25],[home['x'],home['z']-25],[home['x'],home['z']]]
            try:
                candidate=motion(points,holdend,2.,4.,last['yaw'],False,status='tug_return',wheelbase=3.)
                actor['_ignore_parent']=True;ok,_=self.world.clear(actor,candidate,stand['id']);actor.pop('_ignore_parent',None)
                if ok:returning=candidate;break
                return_errors.append(str(_))
            except MotionPlanningError as exc:return_errors.append(str(exc));continue
        if returning is None:
            returning=self.grid_tug_return(actor,plane,last,home,holdend,stand)
        tugframes=concat(approach,hold(pod['dock'],approach[-1]['t'],attach,'tug_attach'),coupled,hold(last,endpush,holdend,'tug_detach'),returning)
        plane['_ignore_parent']=True;ok,reason=self.world.clear(plane,flightframes,stand['id']);plane.pop('_ignore_parent',None)
        if not ok:raise ReservationError(fid+' departure static check:'+str(reason))
        # The aircraft waits at the release point until the tractor has
        # physically returned clear. This is conservative and explicit.
        taxi_delay=max(0.,returning[-1]['t']+float(c.get('engine_start_seconds',60.))-holdend)
        taxi=copy_frames(taxi,taxi_delay);lineup=copy_frames(lineup,taxi_delay);takeoff=copy_frames(takeoff,taxi_delay);holdstart+=taxi_delay
        flightframes=concat(hold(plane['pose'],0,attach,'tug_attach'),push,hold(release,endpush,holdend+taxi_delay,'tug_detach'),taxi,hold(holdpose,holdstart,holdstart+30,'hold_short'),lineup,takeoff)
        pp=intervals(plane,flightframes);tp=intervals(actor,tugframes)
        # Collision admission includes both bodies; their internal coupling
        # bodies are separately checked by the exported independent auditor.
        start=self.available(actor,max(ready,self.actor_free[actor['id']]));shift=start
        runway_start=lineup[0]['t'];runway_duration=takeoff[-1]['t']-runway_start+45.
        for _ in range(100):
            admitted=self.calendar.earliest(pp+tp,shift,ignore=[fid,actor['id']])
            runway_slot=self.book.earliest(route['runway_id'],runway_start+admitted,runway_duration)
            revised=self.available(actor,admitted+runway_slot-(runway_start+admitted))
            if abs(revised-shift)<1e-7:break
            shift=revised
        else:raise ReservationError('Runway and body calendars did not agree')
        self.book.add(route['runway_id'],runway_start+shift,runway_start+shift+runway_duration)
        self.calendar.commit(pp+tp,shift);flightframes=copy_frames(flightframes,shift);tugframes=copy_frames(tugframes,shift)
        relation=copy.deepcopy(relation)
        for key in ['start','end']:relation[key]+=shift
        for row in relation.get('articulation_keyframes',[]):row['t']+=shift
        self.add_frames(actor,tugframes,fid+':towing');self.actor_free[actor['id']]=tugframes[-1]['t']
        for name,t in [('steering_bypass_installed',attach-15),('cockpit_tow_confirmed',attach-10),('wheel_chocks_removed',attach-5),('parking_brake_released',attach),('pushback_started',attach),('parking_brake_set',endpush),('towbar_disconnected',holdend-5),('steering_bypass_removed',holdend),('engine_start_started',returning[-1]['t']),('engines_running',holdend+taxi_delay),('parking_brake_released_for_taxi',holdend+taxi_delay),('taxi_clearance',holdend+taxi_delay),('hold_short',holdstart),('runway_clearance',holdstart+30)]:self.emit(t+shift,name,flight_id=fid,vehicle_id=actor['id'])
        for group in [push,taxi,lineup,takeoff]:self.phase(fid,group[0]['status'],group[0]['t']+shift,group[-1]['t']+shift)
        self.phase(fid,'hold_short',holdstart+shift,holdstart+30+shift)
        self.assignments.append(dict(id=fid+':towing',task_id=fid+':push',flight_id=fid,stand_id=stand['id'],vehicle_id=actor['id'],crew_id='towing_team_'+stand['id'],dispatch_time=shift,service_start=attach+shift,service_end=endpush+shift,planned_service_end=endpush+shift,completion_time=tugframes[-1]['t'],route_segments=[]))
        return flightframes,tugframes,relation

    def grid_tug_return(self,actor,plane,start,home,time_start,stand):
        """Heading-state local search; rounded output is checked again in full."""
        p=plane['pose'];c,s=math.cos(p['yaw']),math.sin(p['yaw'])
        def local(q):
            dx,dz=q['x']-p['x'],q['z']-p['z'];return dx*c-dz*s,dx*s+dz*c
        lead=dict(x=start['x']+math.sin(start['yaw'])*18,z=start['z']+math.cos(start['yaw'])*18)
        sx,sz=local(lead);hx,hz=local(home);step=12.;originx=sx;originz=sz
        targetx=round((hx-originx)/step);targetz=math.floor((hz-24-originz)/step)
        headings=[math.pi/2,0.,-math.pi/2,math.pi]
        startheading=min(range(4),key=lambda d:abs(angle_delta(start['yaw']-p['yaw'],headings[d])))
        first=(0,0,startheading);goal=(targetx,targetz,1);directions=[(1,0),(0,1),(-1,0),(0,-1)]
        free={};parent={};best={first:0.};queue=[(0.,first)]
        check=copy.copy(actor);rad=actor['_radius']+.3;check['_shape']=rectangle(2*rad,2*rad);check['_ignore_parent']=True
        def point(key):return move_local(p,originx+key[0]*step,originz+key[1]*step)
        def valid(key):
            key=key[:2]
            if key in free:return free[key]
            if not (-15<=key[0]<=15 and -7<=key[1]<=27):return False
            x,z=point(key);pose=dict(x=x,z=z,y=0.,yaw=p['yaw'])
            free[key]=self.world.clear(check,hold(pose,0,1,'routing_check'),stand['id'])[0];return free[key]
        while queue:
            _,state=heapq.heappop(queue);cost=best[state]
            if state==goal:break
            for direction,(dx,dz) in enumerate(directions):
                if (direction-state[2])%4==2:continue
                nxt=(state[0]+dx,state[1]+dz,direction)
                if not valid(nxt):continue
                new=cost+step+(3 if direction!=state[2] else 0)
                if new<best.get(nxt,math.inf):
                    best[nxt]=new;parent[nxt]=state;heuristic=step*(abs(nxt[0]-goal[0])+abs(nxt[1]-goal[1]));heapq.heappush(queue,(new+heuristic,nxt))
        if goal not in best:raise ReservationError('No clear heading-state tug return for '+stand['id'])
        states=[goal]
        while states[-1]!=first:states.append(parent[states[-1]])
        states.reverse();prehome=[home['x']-math.sin(home['yaw'])*12,home['z']-math.cos(home['yaw'])*12]
        points=[[start['x'],start['z']]]+[list(point(q)) for q in states]+[prehome,[home['x'],home['z']]]
        frames=motion(points,time_start,2.,4.,start['yaw'],False,status='tug_return',wheelbase=3.)
        actor['_ignore_parent']=True;ok,reason=self.world.clear(actor,frames,stand['id']);actor.pop('_ignore_parent',None)
        if not ok:raise ReservationError('Rounded tug return failed independent static admission:'+str(reason))
        return frames

    def run(self,cancel=None):
        began=time.perf_counter()
        for i in range(self.config['n_flights']):
            if cancel and cancel():raise RuntimeError('Cancelled')
            self.flight(i)
        horizon=self.config['horizon_seconds'];trajectories=[]
        for identity,frames in self.trajectories.items():
            actor=self.actors[identity]
            if actor['kind']=='vehicle' and frames[-1]['t']<horizon:
                try:frames=concat(frames,hold(actor['initial_pose'],frames[-1]['t'],horizon,'parked'))
                except ReservationError as exc:raise ReservationError(identity+':'+str(frames[-1])+':home='+str(actor['initial_pose'])) from exc
            trajectories.append(dict(entity_id=identity,kind=actor['kind'],dimensions=actor['dimensions'],footprint_local=actor['footprint_local'],keyframes=frames,
                **({'vehicle_type':actor['vehicle_type'],'outage_windows':actor.get('outage_windows',[])} if actor['kind']=='vehicle' else dict(aircraft_type=actor['aircraft_type'],active_from=frames[0]['t'],active_until=frames[-1]['t']+.01))))
        for i,event in enumerate(sorted(self.events,key=lambda e:(e['time'],e['type'],e['payload'].get('flight_id','')))):event['id']=f'E{i:07d}'
        self.events.sort(key=lambda e:(e['time'],e['type'],e['payload'].get('flight_id','')))
        completed=int(sum(s['departure']<=horizon for s in self.states.values()));done=int(sum(a['service_end']<=horizon for a in self.assignments if a['task_id'] in {t['id'] for t in self.tasks}))
        cfg=dict(self.config,geo_stands={s['id']:dict(s,aircraft_x=s['x'],aircraft_z=s['z']) for s in self.stands})
        return dict(config=cfg,flights=self.flights,tasks=self.tasks,vehicles=[{k:v for k,v in a.items() if not k.startswith('_')} for a in self.actors.values() if a['kind']=='vehicle'],
            crews=[dict(id=f'C_{cat}_{i}',crew_type=cat) for cat in CATS for i in range(cfg['crew_per_category'])],network=self.layout['network'],assignments=self.assignments,events=self.events,
            final_state=dict(flights=self.states),physical_trajectories=trajectories,physical_obstacles=[dict(id=b['id'],kind='building',polygon=b['polygon']) for b in self.layout['buildings']],
            flight_phases=sorted(self.phases,key=lambda p:(p['flight_id'],p['start'])),service_connections=self.connections,towing_relations=self.relations,
            display_surfaces=self.layout['display_surfaces'],navigation_surfaces=self.layout['surfaces'],aircraft_taxi_network=self.layout['taxi_graph'],runway_geometry=self.layout['runways'],runway_reservations=[dict(runway_id=k,start=a,end=b) for k,rows in self.book.book.items() for a,b in rows],
            layout_metadata={k:v for k,v in self.layout.items() if k in ['capacity_mode','name','source','available_mapped_stands','screened_candidate_count','candidate_rejections','bounds']},
            runtime_seconds=time.perf_counter()-began,diagnostics=dict(completed_flights=completed,censored_flights=cfg['n_flights']-completed,completed_tasks=done,
                fleet_size=sum(a['kind']=='vehicle' for a in self.actors.values()),committed_events=len(self.events),body_reservation_intervals=len(self.calendar.items),body_narrow_tests=self.calendar.tests,
                temporal_admission_shifts=self.calendar.shifts,source_aircraft_types=sorted(set(f['aircraft_type'] for f in self.flights)),objective_delay_min=sum(max(0.,min(horizon,self.states[f['id']]['departure'])-f['deadline'])/60 for f in self.flights)/len(self.flights)),
            system=dict(policy='FULL_FCFS',source_preparation_workers=self.workers,parallel_architecture='Read-only source-mesh preparations in threads; deterministic body/resource commitment; concurrent simulated operations and independent scenario processes',scope='Source-mesh service layers, inferred ports, finite stand-local equipment and shared crews; explicit moving-aircraft cycle; research procedures not an approved airport SOP'))

def run(config,policy='FULL_FCFS',workers=1,**kwargs):return Simulator(config,policy,workers).run(kwargs.get('cancel'))
