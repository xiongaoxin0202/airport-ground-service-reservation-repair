"""Export-only verification with independent interpolation and collision code.

No production calendar, static planner or admission predicate is imported.
Source layers are input geometry, independently posed and tested here.
"""
from __future__ import annotations
from collections import defaultdict
from bisect import bisect_right
import math
import numpy as np
from body_audit import Polygon,unary_union,make_valid
from shapely.affinity import affine_transform
from shapely.geometry import LineString
from shapely.strtree import STRtree
from .assets import low_aircraft_shape,surface_distance

def angle(a,b):return math.atan2(math.sin(b-a),math.cos(b-a))
_times={}
def times(frames):
    key=id(frames)
    if key not in _times:_times[key]=[p['t'] for p in frames]
    return _times[key]
def transform(shape,q):
    c,s=math.cos(q['yaw']),math.sin(q['yaw']);return affine_transform(shape,[c,s,-s,c,q['x'],q['z']])
def point(q,p):
    c,s=math.cos(q['yaw']),math.sin(q['yaw']);return np.array([q['x']+p[0]*c+p[2]*s,q.get('y',0.)+p[1],q['z']-p[0]*s+p[2]*c])
def at(frames,t):
    i=max(0,min(len(frames)-1,bisect_right(times(frames),t)-1));a=frames[i];b=frames[min(i+1,len(frames)-1)]
    u=min(1.,max(0.,(t-a['t'])/(b['t']-a['t']))) if b['t']>a['t'] else 0.
    return dict(x=a['x']+(b['x']-a['x'])*u,z=a['z']+(b['z']-a['z'])*u,y=a.get('y',0.)+(b.get('y',0.)-a.get('y',0.))*u,yaw=a['yaw']+angle(a['yaw'],b['yaw'])*u)
def articulation(r,t):
    f=r['articulation_keyframes'];i=max(0,min(len(f)-1,bisect_right(times(f),t)-1));a=f[i];b=f[min(i+1,len(f)-1)]
    u=min(1.,max(0.,(t-a['t'])/(b['t']-a['t']))) if b['t']>a['t'] else 0.
    return [a[k]+angle(a[k],b[k])*u for k in ['drawbar_yaw_offset_rad','tug_yaw_offset_rad']]
def tug_pose(parent,r,t):
    a,b=articulation(r,t);gear=np.array(r['nose_gear_local']);hitch=np.array(r['tug_hitch_local']);pin=point(parent,gear)
    horizontal=math.sqrt(max(0.,r['towbar_length_m']**2-(hitch[1]-gear[1])**2));end=pin+np.array([horizontal*math.sin(parent['yaw']+a),hitch[1]-gear[1],horizontal*math.cos(parent['yaw']+a)])
    rot=point(dict(x=0.,z=0.,y=0.,yaw=parent['yaw']+b),hitch);pos=end-rot
    q=dict(x=float(pos[0]),y=float(pos[1]),z=float(pos[2]),yaw=parent['yaw']+b)
    error=abs(float(np.linalg.norm(point(q,hitch)-pin))-r['towbar_length_m'])
    return q,error

def validate_result(result,limit=30):
    _times.clear()
    records={r['entity_id']:r for r in result['physical_trajectories']};H=result['config']['horizon_seconds'];issues=[];continuity=[];parts=[];relations=defaultdict(list);parts_by_id=[]
    for r in result['towing_relations']:relations[r['tug_id']].append(r)
    shapes={k:Polygon(v['footprint_local']) for k,v in records.items()}
    radius={k:max(math.hypot(x,z) for x,z in r['footprint_local']) for k,r in records.items()}
    def relation_at(identity,t):return next((r for r in relations.get(identity,[]) if r['start']<=t<r['end']),None)
    def actual(identity,t):
        r=relation_at(identity,t)
        if r:return tug_pose(at(records[r['aircraft_id']]['keyframes'],t),r,t)[0]
        return at(records[identity]['keyframes'],t)
    for identity,r in records.items():
        frames=r['keyframes']
        for a,b in zip(frames,frames[1:]):
            if any(not math.isfinite(float(p[k])) for p in [a,b] for k in ['t','x','z','yaw']):continuity.append(identity+':nonfinite');continue
            if b['t']<a['t']-1e-7:continuity.append(identity+':time_reversal');continue
            if abs(b['t']-a['t'])<1e-7:
                if math.hypot(a['x']-b['x'],a['z']-b['z'])>1e-5 or abs(angle(a['yaw'],b['yaw']))>1e-5:continuity.append(identity+':instantaneous_pose_jump')
                continue
            if a['t']>=H:break
            lo=max(0.,a['t'],r.get('active_from',0.) or 0.);hi=min(H,b['t'],r.get('active_until',H) or H)
            if hi<=lo:continue
            qa,qb=actual(identity,lo),actual(identity,hi);sa,sb=transform(shapes[identity],qa),transform(shapes[identity],qb)
            turning=abs(angle(qa['yaw'],qb['yaw']));pad=radius[identity]*turning**2/8+1e-5
            relation=relation_at(identity,(lo+hi)/2)
            if relation:
                pa=at(records[relation['aircraft_id']]['keyframes'],lo);pb=at(records[relation['aircraft_id']]['keyframes'],hi);aa,ab=articulation(relation,lo),articulation(relation,hi);dp=abs(angle(pa['yaw'],pb['yaw']))
                da=abs(angle(aa[0],ab[0]));db=abs(angle(aa[1],ab[1]));g=math.hypot(relation['nose_gear_local'][0],relation['nose_gear_local'][2]);h=math.hypot(relation['tug_hitch_local'][0],relation['tug_hitch_local'][2]);pad=(g*dp**2+relation['towbar_length_m']*(dp+da)**2+(h+radius[identity])*(dp+db)**2)/8+1e-5
            region=sa if math.hypot(qa['x']-qb['x'],qa['z']-qb['z'])<1e-8 and turning<1e-8 else unary_union([sa,sb]).convex_hull.buffer(pad)
            parts.append(dict(owner=identity,kind=r['kind'],record=r,lo=lo,hi=hi,a=qa,b=qb,shape=region,bounds=region.bounds,low_y=min(qa['y'],qb['y']),high_y=max(qa['y'],qb['y'])+r['dimensions']['height']))
    cells=defaultdict(list);cell=70.;tests=0;collisions=0;static_issues=[];surface_issues=[];static_tests=0
    buildings=[make_valid(Polygon(b['polygon'])) for b in result['physical_obstacles']];btree=STRtree(buildings)
    aprons=[make_valid(Polygon(s.get('polygon',s['points']))) for s in result.get('navigation_surfaces',[]) if s['kind']=='apron']
    apron=unary_union(aprons) if aprons else None
    paved=list(aprons)
    for s in result.get('navigation_surfaces',[]):
        if s['kind'] in ['taxiway','runway']:paved.append(make_valid(Polygon(s.get('polygon',s['points']))))
    graph=result.get('aircraft_taxi_network',{})
    for e in graph.get('edges',{}).values():
        a,b=[graph['nodes'][e[k]] for k in ['a','b']];paved.append(LineString([(a['x'],a['y']),(b['x'],b['y'])]).buffer(13.))
    for r in result.get('runway_geometry',[]):paved.append(LineString(r['points']).buffer(r['width_m']/2))
    pavement=unary_union(paved) if paved else None
    # Construct identical tolerance buffers once, rather than once per segment.
    apron_allow=apron.buffer(.03) if apron is not None else None
    pavement_allow=pavement.buffer(.3) if pavement is not None else None
    for part in parts:
        if part['low_y']<15.:
            for index in btree.query(part['shape']):
                static_tests+=1
                if part['shape'].intersection(buildings[int(index)]).area>1e-6 and len(static_issues)<limit:static_issues.append(dict(entity=part['owner'],building=int(index),time=[part['lo'],part['hi']]))
        if part['kind']=='vehicle' and apron_allow is not None and not apron_allow.covers(part['shape']) and len(surface_issues)<limit:surface_issues.append(dict(entity=part['owner'],reason='body_sweep_outside_apron',time=part['lo']))
        if part['kind']=='aircraft' and max(part['a']['y'],part['b']['y'])<.05 and pavement is not None:
            track=LineString([(part['a']['x'],part['a']['z']),(part['b']['x'],part['b']['z'])])
            if not pavement_allow.covers(track) and len(surface_issues)<limit:surface_issues.append(dict(entity=part['owner'],reason='center_track_outside_pavement',time=part['lo']))
    def keys(box):
        for x in range(math.floor(box[0]/cell),math.floor(box[2]/cell)+1):
            for z in range(math.floor(box[1]/cell),math.floor(box[3]/cell)+1):yield x,z
    def pair(a,b):
        if a['kind']=='aircraft' and b['kind']=='vehicle':plane,vehicle=a,b
        elif b['kind']=='aircraft' and a['kind']=='vehicle':plane,vehicle=b,a
        else:return a['shape'].intersection(b['shape']).area>1e-6
        # Form the vehicle's continuous relative sweep in the aircraft frame.
        lo=max(a['lo'],b['lo']);hi=min(a['hi'],b['hi']);polys=[];parent_turn=0.;lastparent=None;maxrel=0.
        for t in [lo,(lo+hi)/2,hi]:
            qp=actual(plane['owner'],t);qv=actual(vehicle['owner'],t);dx=qv['x']-qp['x'];dz=qv['z']-qp['z'];c,s=math.cos(qp['yaw']),math.sin(qp['yaw'])
            rel=dict(x=dx*c-dz*s,z=dx*s+dz*c,yaw=angle(qp['yaw'],qv['yaw']))
            polys.append(transform(shapes[vehicle['owner']],rel));maxrel=max(maxrel,math.hypot(dx,dz))
            if lastparent is not None:parent_turn+=abs(angle(lastparent,qp['yaw']))
            lastparent=qp['yaw']
        relative=unary_union(polys).convex_hull
        mask=low_aircraft_shape(plane['record']['aircraft_type'],vehicle['record']['dimensions']['height']+.15)
        return relative.intersection(mask).area>1e-6
    for part in sorted(parts,key=lambda p:p['lo']):
        candidates=set()
        for key in keys(part['bounds']):
            # Time is monotone: expired intervals cannot conflict with this
            # or any later part. Prune them without changing the predicate.
            cells[key]=[j for j in cells[key] if parts_by_id[j]['hi']>part['lo']+1e-7]
            candidates.update(cells[key])
        for j in candidates:
            old=parts_by_id[j]
            if old['owner']==part['owner'] or old['hi']<=part['lo']+1e-7 or part['hi']<=old['lo']+1e-7:continue
            if old['high_y']<=part['low_y'] or part['high_y']<=old['low_y']:continue
            if not part['shape'].intersects(old['shape']):continue
            tests+=1
            if pair(part,old):
                collisions+=1
                if len(issues)<limit:issues.append(dict(kind='body_overlap',a=part['owner'],b=old['owner'],time=[max(part['lo'],old['lo']),min(part['hi'],old['hi'])]))
        j=len(parts_by_id);parts_by_id.append(part)
        for key in keys(part['bounds']):cells[key].append(j)
    coupling_errors=[];maxhitch=0.;coupling_samples=0
    for r in result['towing_relations']:
        parent=records[r['aircraft_id']]
        for t in np.linspace(r['start'],r['end'],61):
            q,error=tug_pose(at(parent['keyframes'],float(t)),r,float(t));maxhitch=max(maxhitch,error);coupling_samples+=1
            if error>1e-6:coupling_errors.append(r['id'])
    connection_issues=[];surface_errors=[];lengths=[]
    for c in result['service_connections']:
        for t in [c['start']+1e-5,(c['start']+c['end'])/2,c['end']-1e-5]:
            v=actual(c['vehicle_id'],t);vp=point(v,c['vehicle_anchor_local'])
            target=c.get('target_vehicle_id')
            if target:tp=point(actual(target,t),c['target_anchor_local'])
            else:tp=point(actual(c['flight_id'],t),c['aircraft_anchor_local'])
            lengths.append(float(np.linalg.norm(vp-tp)))
            if not target:
                typ=records[c['flight_id']]['aircraft_type'];distance=surface_distance(typ,c['aircraft_anchor_local'])
                if distance>1e-4:surface_errors.append(dict(connection=c['id'],distance_m=distance))
            for identity in [c['vehicle_id'],target or c['flight_id']]:
                qa,qb=actual(identity,max(c['start'],t-.001)),actual(identity,min(c['end']-1e-7,t+.001))
                if math.hypot(qa['x']-qb['x'],qa['z']-qb['z'])>1e-5:connection_issues.append(dict(connection=c['id'],reason='connected_body_moving'))
    sop=[]
    for f in result['flights']:
        fid=f['id'];tow=next(r for r in result['towing_relations'] if r['aircraft_id']==fid and r['phase']=='pushback');tasks=[a for a in result['assignments'] if a['flight_id']==fid and not a['task_id'].endswith(':push')]
        for task in tasks:
            if task['completion_time']>tow['start']+1e-6:sop.append(fid+':equipment_not_clear_before_tow')
        taxi=next(p for p in result['flight_phases'] if p['flight_id']==fid and p['phase']=='taxi_out')
        if taxi['start']<tow['end']-1e-6:sop.append(fid+':taxi_before_disconnect')
    for runway in {r['runway_id'] for r in result.get('runway_reservations',[])}:
        leases=sorted((r['start'],r['end']) for r in result['runway_reservations'] if r['runway_id']==runway)
        if any(b[0]<a[1]-1e-7 for a,b in zip(leases,leases[1:])):sop.append(runway+':overlapping_runway_authorities')
    vehicles={v['id']:v for v in result['vehicles']}
    for assignment in result['assignments']:
        for start,end in vehicles[assignment['vehicle_id']].get('outage_windows',[]):
            if start<=assignment['dispatch_time']<end:sop.append(assignment['id']+':dispatch_while_unavailable')
    return dict(passed=not(collisions or continuity or coupling_errors or connection_issues or surface_errors or sop or static_issues or surface_issues),collision_count=collisions,issues=issues,
        continuity_issues=continuity[:limit],coupling_issues=coupling_errors[:limit],stationary_connection_issues=connection_issues[:limit],source_surface_issues=surface_errors[:limit],sop_issues=sop[:limit],
        building_issues=static_issues,drivable_surface_issues=surface_issues,static_tests=static_tests,
        trajectory_intervals=len(parts),narrow_tests=tests,coupling_samples=coupling_samples,max_towbar_length_error_m=maxhitch,max_service_connector_chord_m=max(lengths,default=0.),
        scope='Independent export interpolation, height-aware source aircraft layers, continuous linear-sweep bounds and curved coupling samples; inferred ports and engineering procedures are not OEM or airport certification')

